"""How much did a cheaper model change the answers, and which frames should a person check?

Compares two asl-replay result files made from the same recording with different
models (typically a float model and its 8-bit version, see quantize_int8.py):

* **Top-1 agreement**: the share of frames whose highest-scoring class is the same,
  with an exact Clopper-Pearson interval. With ``--min-agreement`` the limit is
  reported as shown met (whole interval above it), shown violated (whole interval
  below) or inconclusive, the same three outcomes Prediction Diff uses.
* **Agreement where it matters**: the same, restricted to frames the float model was
  sure of (top-1 probability at least 0.5). Classifiers often spread probability over
  near-equal classes, and a swap between two near-ties says little.
* **Top-5 overlap** and the cosine similarity of the two score vectors per frame.
* **Which frames to check first.** A frame is more likely to change when the float
  model was unsure, that is when its top two classes had close probabilities. The
  report ranks frames by that margin and states how well it ranks the frames that
  actually changed (AUROC, and the share of changed frames among the 10% least sure).

Outputs are compared as recorded; frames are matched by ID and must carry the same
input hash. Agreement is between models, not with ground truth: a frame where both
are wrong in the same way counts as agreeing.

    python3 native/tools/fidelity.py float.jsonl int8.jsonl [more pairs ...] --min-agreement 0.95 \
        --json fidelity.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare import load  # noqa: E402


def _betainc_inverse(p, a, b):
    """Inverse of the regularized incomplete beta function by bisection (exact enough)."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _betainc(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _betainc(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    # Continued fraction (Numerical Recipes 6.4), symmetric switch for convergence.
    if x > (a + 1) / (a + b + 2):
        return 1.0 - _betainc(b, a, 1 - x)
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    ) / a
    f, c, d = 1.0, 1.0, 0.0
    for i in range(400):
        m = i // 2
        if i == 0:
            num = 1.0
        elif i % 2 == 0:
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            num = -((a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1.0 + num * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + num / (c if abs(c) > 1e-300 else 1e-300)
        f *= c * d
        if abs(1.0 - c * d) < 1e-15:
            break
    return front * (f - 1.0)


def clopper_pearson(k, n, confidence=0.95):
    alpha = 1 - confidence
    low = 0.0 if k == 0 else _betainc_inverse(alpha / 2, k, n - k + 1)
    high = 1.0 if k == n else _betainc_inverse(1 - alpha / 2, k + 1, n - k)
    return low, high


def softmax(values):
    top = max(values)
    exps = [math.exp(v - top) for v in values]
    total = sum(exps)
    return [e / total for e in exps]


def auroc(scores, labels):
    """P(score of a positive > score of a negative), ties counted half."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    ranked = sorted((s, y) for s, y in zip(scores, labels))
    rank_sum, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        mean_rank = (i + 1 + j) / 2
        rank_sum += mean_rank * sum(1 for k in range(i, j) if ranked[k][1])
        i = j
    return (rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def frame_rows(reference, candidate, recording):
    ref = {r["frame_id"]: r for r in reference}
    cand = {r["frame_id"]: r for r in candidate}
    if set(ref) != set(cand):
        raise ValueError(f"{recording}: the two runs cover different frames")
    rows = []
    for frame in sorted(ref):
        a, b = ref[frame], cand[frame]
        if a["input_sha256"] != b["input_sha256"]:
            raise ValueError(f"{recording}/{frame}: inputs differ")
        pa = softmax(a["output"])
        order = sorted(range(len(pa)), key=lambda i: (-pa[i], i))
        dot = sum(x * y for x, y in zip(a["output"], b["output"]))
        norm = math.sqrt(sum(x * x for x in a["output"]) * sum(y * y for y in b["output"]))
        rows.append(
            {
                "recording": recording,
                "frame_id": frame,
                "top1_reference": a["top_indices"][0],
                "top1_candidate": b["top_indices"][0],
                "agree": a["top_indices"][0] == b["top_indices"][0],
                "top5_overlap": len(set(a["top_indices"]) & set(b["top_indices"])) / 5,
                "cosine": dot / norm if norm else 1.0,
                "reference_margin": pa[order[0]] - pa[order[1]],
                "reference_top1_probability": pa[order[0]],
            }
        )
    return rows


def assess(rows, min_agreement=None, confidence=0.95):
    n = len(rows)
    k = sum(r["agree"] for r in rows)
    low, high = clopper_pearson(k, n, confidence)
    changed = [not r["agree"] for r in rows]
    margins = [r["reference_margin"] for r in rows]
    # Low margin = more likely to change, so score by -margin.
    score = auroc([-m for m in margins], changed)
    confident = [r for r in rows if r["reference_top1_probability"] >= 0.5]
    kc = sum(r["agree"] for r in confident)
    ranked = sorted(rows, key=lambda r: (r["reference_margin"], r["recording"], r["frame_id"]))
    tenth = ranked[: max(1, n // 10)]
    out = {
        "frames": n,
        "top1_agreement": k / n,
        "top1_agreement_interval": [low, high],
        "interval_confidence": confidence,
        "frames_changed": n - k,
        "confident_frames": {
            "rule": "reference model's top-1 probability at least 0.5",
            "frames": len(confident),
            "top1_agreement": kc / len(confident) if confident else None,
            "top1_agreement_interval": list(clopper_pearson(kc, len(confident), confidence))
            if confident
            else None,
        },
        "mean_top5_overlap": sum(r["top5_overlap"] for r in rows) / n,
        "min_cosine": min(r["cosine"] for r in rows),
        "median_cosine": sorted(r["cosine"] for r in rows)[n // 2],
        "review_ranking": {
            "rule": "frames ordered by the float model's top-1 minus top-2 probability, smallest first",
            "auroc_for_changed_frames": score,
            "changed_frames_in_least_sure_tenth": sum(not r["agree"] for r in tenth),
            "least_sure_tenth_size": len(tenth),
            "share_of_changed_frames_caught_in_tenth": (
                sum(not r["agree"] for r in tenth) / (n - k) if n > k else None
            ),
        },
        "check_first": [
            {key: r[key] for key in ("recording", "frame_id", "reference_margin", "agree")}
            for r in ranked[:20]
        ],
    }
    if min_agreement is not None:
        status = (
            "shown met" if low >= min_agreement else "shown violated" if high < min_agreement
            else "inconclusive"
        )
        out["limit"] = {"min_top1_agreement": min_agreement, "status": status}
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("results", type=Path, nargs="+", help="pairs: reference.jsonl candidate.jsonl ...")
    p.add_argument("--min-agreement", type=float)
    p.add_argument("--confidence", type=float, default=0.95)
    p.add_argument("--json", type=Path)
    p.add_argument("--fail-on", choices=("never", "violation", "unproven"), default="never")
    a = p.parse_args()
    if len(a.results) % 2:
        p.exit(2, "give result files in reference/candidate pairs\n")
    rows = []
    try:
        for ref, cand in zip(a.results[::2], a.results[1::2]):
            rows += frame_rows(load(ref), load(cand), ref.parent.name or ref.stem)
    except (ValueError, OSError) as error:
        p.exit(2, f"fidelity: {error}\n")
    result = assess(rows, a.min_agreement, a.confidence)
    low, high = result["top1_agreement_interval"]
    print(
        f"{result['frames']} frames: top-1 agreement {result['top1_agreement']:.2%} "
        f"({low:.2%} to {high:.2%}), {result['frames_changed']} changed; "
        f"top-5 overlap {result['mean_top5_overlap']:.3f}"
    )
    cf = result["confident_frames"]
    if cf["frames"]:
        clow, chigh = cf["top1_agreement_interval"]
        print(
            f"frames the float model was sure of (top-1 probability >= 0.5): {cf['frames']}, "
            f"agreement {cf['top1_agreement']:.2%} ({clow:.2%} to {chigh:.2%})"
        )
    rr = result["review_ranking"]
    if rr["auroc_for_changed_frames"] is not None:
        print(
            f"check-first ranking: AUROC {rr['auroc_for_changed_frames']:.3f}; least-sure tenth holds "
            f"{rr['changed_frames_in_least_sure_tenth']} of {result['frames_changed']} changed frames"
        )
    if "limit" in result:
        print(f"limit top-1 agreement >= {a.min_agreement:g}: {result['limit']['status']}")
    if a.json:
        a.json.write_text(json.dumps({**result, "rows": rows}, indent=1) + "\n")
    status = result.get("limit", {}).get("status")
    if a.fail_on == "violation" and status == "shown violated":
        return 1
    if a.fail_on == "unproven" and status in ("shown violated", "inconclusive"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
