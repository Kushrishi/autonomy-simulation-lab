"""Randomized paired A/B replay benchmark with exact output parity and exact CIs.

Runs a baseline and a candidate ``asl-replay`` on the same recording and model
for N pairs. Within each pair the run order is randomized from a recorded seed
and balanced (half AB, half BA), after W discarded warm-up runs per arm. Every
measured run must reproduce the first baseline run's outputs exactly (scores,
top indices and identities except the binary); any difference stops the
benchmark, because a speed comparison between different outputs is not a
like-for-like optimization result.

Analysis treats each pair as one unit and summarizes ln(candidate/baseline)
for whole-process wall time and for each per-run stage total. Decode and
inference are expected to be unchanged by a preprocessing-only change, so they
act as negative controls for the design on the measured host.

Results describe the measured host, workload and binaries, not a general
throughput guarantee.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare import compare, load  # noqa: E402
from paired_stats import summarize_log_ratios  # noqa: E402

STAGES = ("decode", "preprocess", "inference", "total")
SCHEMA = "asl-paired-benchmark-v1"


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plan_orders(pairs, seed):
    """Balanced randomized orders: exactly floor/ceil(N/2) pairs start with A."""
    orders = ["AB"] * (pairs // 2) + ["BA"] * (pairs - pairs // 2)
    random.Random(seed).shuffle(orders)
    return orders


def measured_run(command, stdout_path, stderr_path, timeout):
    if not hasattr(os, "wait4"):
        raise ValueError("per-child resource measurement requires Linux/macOS wait4")
    start = time.perf_counter()
    with stdout_path.open("x") as stdout, stderr_path.open("x") as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        deadline = start + timeout
        while True:
            pid, status, usage = os.wait4(process.pid, os.WNOHANG)
            if pid:
                break
            if time.perf_counter() > deadline:
                process.kill()
                os.wait4(process.pid, 0)
                raise ValueError("run exceeded timeout; outputs preserved")
            time.sleep(0.002)
    wall = time.perf_counter() - start
    return {
        "returncode": os.waitstatus_to_exitcode(status),
        "wall_seconds": wall,
        "child_cpu_seconds": usage.ru_utime + usage.ru_stime,
        "peak_child_rss_bytes": int(usage.ru_maxrss)
        * (1 if platform.system() == "Darwin" else 1024),
    }


def parity(reference, records):
    """Exact comparison; only the run's own timings may differ."""
    report = compare(reference, records, atol=0, rtol=0)
    return not (
        report["missing"]
        or report["extra"]
        or report["reordered"]
        or report["changed_frames"]
    )


def benchmark(
    baseline,
    candidate,
    manifest,
    model,
    model_sha,
    output,
    pairs=30,
    warmup=2,
    seed=None,
    preprocessing="asl-imagenet-center-v1",
    graph_optimization="disabled",
    confidence=0.95,
    timeout=600,
    candidate_model=None,
    candidate_model_sha=None,
    candidate_graph_optimization=None,
):
    """With ``candidate_model`` the arms run different models (for example an 8-bit
    model against its float source). Outputs then differ by design, so each arm must
    instead reproduce its own first run exactly; how far the outputs differ is the
    job of fidelity.py, not of this timing benchmark."""
    if not 6 <= pairs <= 300:
        raise ValueError("pairs must be 6..300 (n >= 6 is needed for a 95% median CI)")
    if not 0 <= warmup <= 10:
        raise ValueError("warmup must be 0..10")
    if not 0.5 < confidence < 1:
        raise ValueError("confidence must be in (0.5, 1)")
    seed = random.SystemRandom().randrange(2**32) if seed is None else int(seed)
    binaries = {"A": Path(baseline).resolve(), "B": Path(candidate).resolve()}
    manifest, model = Path(manifest).resolve(), Path(model).resolve()
    output = Path(output).resolve()
    models = {"A": model, "B": Path(candidate_model).resolve() if candidate_model else model}
    shas = {"A": model_sha, "B": candidate_model_sha if candidate_model else model_sha}
    levels = {"A": graph_optimization, "B": candidate_graph_optimization or graph_optimization}
    same_model = candidate_model is None
    identities = {
        "baseline_binary": sha256(binaries["A"]),
        "candidate_binary": sha256(binaries["B"]),
        "manifest": sha256(manifest),
        "model": sha256(model),
    }
    if not same_model:
        identities["candidate_model"] = sha256(models["B"])
        if identities["candidate_model"] != shas["B"]:
            raise ValueError("candidate model SHA-256 mismatch before execution")
    if identities["model"] != model_sha:
        raise ValueError("model SHA-256 mismatch before execution")
    output.mkdir()
    orders = plan_orders(pairs, seed)
    plan = {
        "schema": SCHEMA,
        "seed": seed,
        "pairs": pairs,
        "warmup_runs_per_arm": warmup,
        "orders": orders,
        "identities": identities,
        "preprocessing": preprocessing,
        "graph_optimization": graph_optimization,
        "candidate_graph_optimization": levels["B"],
        "parity_rule": "every run matches the first baseline run"
        if same_model
        else "each arm matches its own first run (different models)",
        "confidence": confidence,
        "host": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "decision_rule": "candidate is faster only if the whole CI lies above 0% reduction",
    }
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")

    references = {}
    runs = []

    def execute(arm, label):
        result = output / f"{label}.jsonl"
        command = [
            str(binaries[arm]),
            "run",
            str(manifest),
            "--model",
            str(models[arm]),
            "--model-sha",
            shas[arm],
            "--preprocessing",
            preprocessing,
            "--graph-optimization",
            levels[arm],
            "--out",
            str(result),
        ]
        run = measured_run(
            command,
            output / f"{label}.stdout.txt",
            output / f"{label}.stderr.txt",
            timeout,
        )
        if run["returncode"]:
            raise ValueError(f"{label} failed; see retained stderr")
        for suffix in (".partial", ".lock"):
            if Path(str(result) + suffix).exists():
                raise ValueError(f"{label} left publication residue")
        if sha256(binaries[arm]) != identities[
            "baseline_binary" if arm == "A" else "candidate_binary"
        ]:
            raise ValueError("binary changed during benchmark")
        records = load(result)
        key = "A" if same_model else arm
        if key not in references:
            references[key] = records
        exact = parity(references[key], records)
        stage_totals = {
            stage: math.fsum(r["latency_ms"][stage] for r in records) for stage in STAGES
        }
        row = {
            "label": label,
            "arm": "baseline" if arm == "A" else "candidate",
            **run,
            "frames": len(records),
            "stage_totals_ms": stage_totals,
            "exact_parity_with_reference": exact,
        }
        runs.append(row)
        if not exact:
            raise ValueError(f"{label} outputs differ from the reference run")
        return row

    try:
        for w in range(warmup):
            for arm in "AB":
                execute(arm, f"warmup-{w}-{arm}")
        measured = []
        for index, order in enumerate(orders):
            pair = {}
            for arm in order:
                pair[arm] = execute(arm, f"pair-{index:03d}-{arm}")
            measured.append(
                {
                    "pair": index,
                    "order": order,
                    "baseline": pair["A"]["label"],
                    "candidate": pair["B"]["label"],
                    "wall_log_ratio": math.log(
                        pair["B"]["wall_seconds"] / pair["A"]["wall_seconds"]
                    ),
                    "stage_log_ratios": {
                        stage: math.log(
                            pair["B"]["stage_totals_ms"][stage]
                            / pair["A"]["stage_totals_ms"][stage]
                        )
                        for stage in STAGES
                    },
                }
            )
    except BaseException as error:
        (output / "failed.json").write_text(
            json.dumps(
                {"error": f"{type(error).__name__}: {error}", "completed_runs": runs},
                indent=2,
            )
            + "\n"
        )
        raise

    def by_order(order):
        values = [p["wall_log_ratio"] for p in measured if p["order"] == order]
        return 100 * (1 - math.exp(sorted(values)[len(values) // 2])) if values else None

    report = {
        **plan,
        "runs": runs,
        "pair_results": measured,
        "all_measured_runs_exact_parity": all(r["exact_parity_with_reference"] for r in runs),
        "whole_process_wall": summarize_log_ratios(
            [p["wall_log_ratio"] for p in measured], confidence
        ),
        "stage_totals": {
            stage: summarize_log_ratios(
                [p["stage_log_ratios"][stage] for p in measured], confidence
            )
            for stage in STAGES
        },
        "order_effect_check": {
            "median_wall_reduction_percent_AB": by_order("AB"),
            "median_wall_reduction_percent_BA": by_order("BA"),
        },
        "scope": (
            "Pairs are the experimental unit. Intervals are exact distribution-free "
            "intervals for this host, workload and pair of binaries; they do not "
            "cover other hosts, recordings, models or compilers."
        ),
    }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    (output / "trust-report.json").write_text(
        json.dumps(trust_report(report), indent=2, allow_nan=False) + "\n"
    )
    return report


STAGE_WORDS = {
    "decode": "image decoding",
    "preprocess": "preprocessing",
    "inference": "model inference",
    "total": "all three stages",
}


def _speed_claim(claim_id, what, summary, confidence, data):
    ci = summary["median_ci"]
    if ci is None:
        status, rng = "unclear", None
    else:
        low, high = ci["low_percent"], ci["high_percent"]
        status = "shown" if low > 0 else "not shown" if high < 0 else "unclear"
        rng = {
            "kind": "confidence interval",
            "level": confidence,
            "achieved_coverage": ci["achieved_coverage"],
            "low": {"value": round(low, 3), "text": f"{low:.1f}"},
            "high": {"value": round(high, 3), "text": f"{high:.1f}"},
            "method": "exact distribution-free interval for the median of paired runs",
        }
    value = summary["median_reduction_percent"]
    claim = {
        "id": claim_id,
        "question": f"Is the candidate faster at {what}?",
        "status": status,
        "measure": f"median reduction in {what} time, {summary['pairs']} paired runs",
        "unit": "%",
        "value": {"value": round(value, 3), "text": f"{value:.1f}"},
        "range": rng,
        "evidence": {"data": data},
        "limits": [
            "This host, workload, model and pair of binaries only",
            "Speed only; output equality is a separate check",
        ],
    }
    if rng is None:
        claim["no_range_because"] = "too few pairs for an exact interval at this level"
    return claim


def trust_report(report):
    """The run's results in the trust-report/1 format shared across projects.

    See https://kushrishi.com/trust. Positive values are reductions in time.
    """
    confidence = report["confidence"]
    data = f"{report['pairs']} randomized pairs on {report['host']}"
    claims = [
        _speed_claim("whole-run", "the whole run", report["whole_process_wall"],
                     confidence, data)
    ]
    for stage in STAGES:
        claims.append(_speed_claim(stage, STAGE_WORDS[stage],
                                   report["stage_totals"][stage], confidence, data))
    measured = [r for r in report["runs"] if not r["label"].startswith("warmup")]
    exact = sum(bool(r["exact_parity_with_reference"]) for r in measured)
    claims.append({
        "id": "output-parity",
        "question": "Are model outputs bit-identical to the reference in every run?",
        "status": "shown" if exact == len(measured) else "not shown",
        "measure": f"measured runs whose outputs matched the reference exactly, of {len(measured)}",
        "unit": "",
        "value": {"value": exact, "text": str(exact)},
        "range": None,
        "no_range_because": "this is an exact count, not an estimate",
        "evidence": {"data": data},
        "limits": ["Equality with the reference outputs, not accuracy or safety"],
    })
    return {
        "format": "trust-report/1",
        "kind": "run",
        "project": "Navigation & Replay",
        "question": "Is the candidate build faster than the baseline, with identical outputs?",
        "claims": claims,
    }


def describe(summary):
    ci = summary["median_ci"]
    hl = summary["hodges_lehmann_ci"]
    text = f"median {summary['median_reduction_percent']:.2f}%"
    if ci:
        text += (
            f" [{ci['low_percent']:.2f}, {ci['high_percent']:.2f}]"
            f" ({ci['achieved_coverage']:.1%} exact)"
        )
    text += f"; HL {summary['hodges_lehmann_reduction_percent']:.2f}%"
    if hl:
        text += f" [{hl['low_percent']:.2f}, {hl['high_percent']:.2f}]"
    text += (
        f"; faster in {summary['candidate_faster_pairs']}/{summary['pairs']} pairs"
        f"; sign p={summary['sign_test_p']:.2g}"
    )
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name in ("baseline", "candidate", "manifest", "model", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--model-sha", required=True)
    p.add_argument("--pairs", type=int, default=30)
    p.add_argument("--warmup", type=int, default=2)
    p.add_argument("--seed", type=int)
    p.add_argument("--preprocessing", default="asl-imagenet-center-v1")
    p.add_argument("--graph-optimization", default="disabled")
    p.add_argument("--confidence", type=float, default=0.95)
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--candidate-model", type=Path, help="run the candidate arm on another model")
    p.add_argument("--candidate-model-sha")
    p.add_argument("--candidate-graph-optimization")
    a = p.parse_args()
    if a.candidate_model and not a.candidate_model_sha:
        p.exit(2, "--candidate-model needs --candidate-model-sha\n")
    try:
        report = benchmark(
            a.baseline,
            a.candidate,
            a.manifest,
            a.model,
            a.model_sha,
            a.output,
            a.pairs,
            a.warmup,
            a.seed,
            a.preprocessing,
            a.graph_optimization,
            a.confidence,
            a.timeout,
            a.candidate_model,
            a.candidate_model_sha,
            a.candidate_graph_optimization,
        )
    except (ValueError, OSError, KeyError, TypeError) as error:
        p.exit(2, f"paired benchmark failed: {error}\n")
    print(f"pairs: {report['pairs']} (seed {report['seed']}), exact parity: "
          f"{report['all_measured_runs_exact_parity']}")
    print("whole-process wall:", describe(report["whole_process_wall"]))
    for stage in STAGES:
        print(f"{stage} stage total:", describe(report["stage_totals"][stage]))
    print(f"report: {Path(a.output).resolve() / 'report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
