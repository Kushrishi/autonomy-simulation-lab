"""Does the paired benchmark call speed changes more reliably than hyperfine or pyperf?

Carries out native/SPEED_CLAIM_COMPARISON_PROTOCOL.md. Each experiment compares the
baseline ``asl-replay`` build with one other build, using the same budget per method:
12 executions of each build.

* ``paired``: this project's ``paired_benchmark.py``, 2 warm-ups per build then 10
  randomized balanced pairs; a claim when the exact interval for the whole-process
  wall time excludes 0%.
* ``paired_hl``: the same paired runs, with a claim when the Hodges-Lehmann interval
  (exact Wilcoxon signed-rank inversion) excludes 0%. Added for the retest in
  native/SPEED_CLAIM_RETEST_PROTOCOL.md; it costs no extra runs.
* ``hyperfine``: hyperfine 1.19.0, ``-N --warmup 2 --runs 10``, baseline listed first;
  a claim when hyperfine's own ``scripts/welch_ttest.py`` (Welch t-test) gives p < 0.05.
* ``pyperf``: pyperf 2.11.0, ``command -p 12 -n 1 -w 0 -l 1`` for each build, baseline
  first; a claim when ``compare_to``'s significance check (two-sample t-test) fires.

Each claim is "slower", "faster" or none, by the sign of the estimate. The methods
run in a random order inside each experiment, so all three see the same host.

    python native/tools/speed_claim_comparison.py --baseline B --builds null=B2 \
        small=S large=L --manifest M --model MODEL --model-sha SHA \
        --hyperfine H --welch W --pyperf-python P --experiments null=40 small=25 \
        large=25 --out OUT
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261216


def run_args(binary: Path, args, out: Path) -> list[str]:
    return [
        str(binary), "run", str(args.manifest), "--model", str(args.model),
        "--model-sha", args.model_sha, "--preprocessing", "asl-imagenet-center-v1",
        "--graph-optimization", "disabled", "--out", str(out),
    ]  # fmt: skip


def _claim(ci: dict) -> str | None:
    """'faster' or 'slower' when the interval for the reduction excludes 0%."""
    if ci["low_percent"] > 0:
        return "faster"
    if ci["high_percent"] < 0:
        return "slower"
    return None


def paired(args, build: Path, seed: int, work: Path) -> dict:
    out = work / "paired"
    subprocess.run(
        [
            sys.executable, str(HERE / "paired_benchmark.py"), str(args.baseline), str(build),
            str(args.manifest), str(args.model), str(out), "--model-sha", args.model_sha,
            "--pairs", "10", "--warmup", "2", "--seed", str(seed),
        ],
        check=True, capture_output=True,
    )  # fmt: skip
    report = json.loads((out / "report.json").read_text())
    wall = report["whole_process_wall"]
    ci = wall["median_ci"]
    claim = _claim(ci)
    times = {"A": [], "B": []}
    for run in report["runs"]:
        if not run["label"].startswith("warmup"):
            times["A" if run["arm"] == "baseline" else "B"].append(run["wall_seconds"])
    hl = wall["hodges_lehmann_ci"]
    return {
        "claim": claim,
        "estimate_percent": wall["median_reduction_percent"],
        "interval_percent": [ci["low_percent"], ci["high_percent"]],
        "times": times,
        "wall_log_ratios": [p["wall_log_ratio"] for p in report["pair_results"]],
        # Same runs, read with the signed-rank interval (SPEED_CLAIM_RETEST_PROTOCOL.md).
        "hodges_lehmann": {
            "claim": _claim(hl),
            "estimate_percent": wall["hodges_lehmann_reduction_percent"],
            "interval_percent": [hl["low_percent"], hl["high_percent"]],
        },
    }


def hyperfine(args, build: Path, work: Path) -> dict:
    out = work / "hf.jsonl"
    export = work / "hf.json"
    subprocess.run(
        [
            str(args.hyperfine), "-N", "--warmup", "2", "--runs", "10", "--style", "none",
            "--prepare", f"rm -f {out}", "--export-json", str(export),
            " ".join(run_args(args.baseline, args, out)), " ".join(run_args(build, args, out)),
        ],
        check=True, capture_output=True,
    )  # fmt: skip
    welch = subprocess.run(
        [str(args.pyperf_python), str(args.welch), str(export)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    p_value = float(re.search(r"p = ([0-9.e+-]+|nan)", welch).group(1))
    results = json.loads(export.read_text())["results"]
    base, cand = results[0]["mean"], results[1]["mean"]
    claim = None
    if p_value < 0.05:
        claim = "faster" if cand < base else "slower"
    return {
        "claim": claim,
        "estimate_percent": 100 * (1 - cand / base),
        "p_value": p_value,
        "times": {"A": results[0]["times"], "B": results[1]["times"]},
    }


def pyperf(args, build: Path, work: Path) -> dict:
    files = {}
    for arm, binary in (("A", args.baseline), ("B", build)):
        out = work / f"pp-{arm}.jsonl"
        command = " ".join(run_args(binary, args, out))
        files[arm] = work / f"pp-{arm}.json"
        subprocess.run(
            [
                str(args.pyperf_python), "-m", "pyperf", "command", "-p", "12", "-n", "1",
                "-w", "0", "-l", "1", "-q", "--name", arm, "-o", str(files[arm]), "--",
                "sh", "-c", f"rm -f {out}; exec {command}",
            ],
            check=True, capture_output=True,
        )  # fmt: skip
    check = (
        "import json, sys, pyperf\n"
        "from pyperf._compare import is_significant_benchs\n"
        "a = pyperf.Benchmark.load(sys.argv[1]); b = pyperf.Benchmark.load(sys.argv[2])\n"
        "s, t = is_significant_benchs(a, b)\n"
        "print(json.dumps({'significant': s, 't': t, 'A': a.get_values(), 'B': b.get_values()}))\n"
    )
    result = json.loads(
        subprocess.run(
            [str(args.pyperf_python), "-c", check, str(files["A"]), str(files["B"])],
            check=True, capture_output=True, text=True,
        ).stdout
    )  # fmt: skip
    base = sum(result["A"]) / len(result["A"])
    cand = sum(result["B"]) / len(result["B"])
    claim = None
    if result["significant"]:
        claim = "faster" if cand < base else "slower"
    return {
        "claim": claim,
        "estimate_percent": 100 * (1 - cand / base),
        "t_score": result["t"],
        "times": {"A": result["A"], "B": result["B"]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("--baseline", "--manifest", "--model", "--hyperfine", "--welch"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--pyperf-python", type=Path, required=True)
    parser.add_argument("--model-sha", required=True)
    parser.add_argument("--builds", nargs="+", required=True, help="condition=binary")
    parser.add_argument(
        "--experiments", nargs="+", required=True, help="condition=count"
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    builds = {k: Path(v) for k, v in (item.split("=", 1) for item in args.builds)}
    counts = {k: int(v) for k, v in (item.split("=", 1) for item in args.experiments)}
    rng = random.Random(args.seed)
    # Interleave conditions so that slow drift in the host is spread over all of them.
    schedule = [c for c, n in counts.items() for _ in range(n)]
    rng.shuffle(schedule)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    log = args.out.with_suffix(".jsonl")
    done = []
    if log.exists():
        done = [
            json.loads(line) for line in log.read_text().splitlines() if line.strip()
        ]
    for index, condition in enumerate(schedule):
        order = ["paired", "hyperfine", "pyperf"]
        rng.shuffle(order)
        seed = rng.randrange(1 << 30)
        if index < len(done):
            continue
        record = {"index": index, "condition": condition, "order": order, "results": {}}
        started = time.time()
        for method in order:
            work = Path(tempfile.mkdtemp(prefix=f"speed-{method}-"))
            try:
                if method == "paired":
                    record["results"][method] = paired(
                        args, builds[condition], seed, work
                    )
                elif method == "hyperfine":
                    record["results"][method] = hyperfine(args, builds[condition], work)
                else:
                    record["results"][method] = pyperf(args, builds[condition], work)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        record["results"]["paired_hl"] = record["results"]["paired"]["hodges_lehmann"]
        record["seconds"] = time.time() - started
        with log.open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        done.append(record)
        print(index, condition, {m: r["claim"] for m, r in record["results"].items()},
              f"{record['seconds']:.0f}s", file=sys.stderr, flush=True)  # fmt: skip

    summary = {"conditions": {}}
    for condition in counts:
        rows = [r for r in done if r["condition"] == condition]
        summary["conditions"][condition] = {
            method: {
                "experiments": len(rows),
                "slower": sum(r["results"][method]["claim"] == "slower" for r in rows),
                "faster": sum(r["results"][method]["claim"] == "faster" for r in rows),
            }
            for method in ("paired", "paired_hl", "hyperfine", "pyperf")
            if all(method in r["results"] for r in rows)
        }
    args.out.write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
