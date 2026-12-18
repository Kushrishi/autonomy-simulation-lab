# Speed claims, retest with a signed-rank interval: protocol

Fixed on 18 December 2026, before the retest was run. Script:
[`tools/speed_claim_comparison.py`](tools/speed_claim_comparison.py). Earlier test:
[SPEED_CLAIM_COMPARISON.md](SPEED_CLAIM_COMPARISON.md).

## Why a retest

In the first comparison the paired benchmark ranked second of three, behind pyperf.
It made the fewest false claims between identical builds (1 of 40) but found the
planted slowdowns least often (1 of 25 small, 2 of 25 large). Its claim rule was
the cause: the exact interval for a median uses only the direction of each pair, so
with 10 pairs it calls a change only when at least 9 point the same way.

The fix is to read the same pairs with an interval that also uses their size: the
Hodges-Lehmann interval, inverted from the exact Wilcoxon signed-rank distribution.
The tool already computes it for every run. It assumes the paired log ratios are
symmetric about their centre, which the median interval does not. The fix was chosen
from that reason alone. The first comparison kept no per-pair data, so it could not
be tuned on them.

## Question

With 12 executions of each build, does the paired benchmark with the signed-rank
interval call speed changes more reliably than hyperfine and pyperf?

## Methods

Each experiment compares the baseline build with one other build. Every method gets
12 executions of each build, as before.

- Paired benchmark, signed-rank (`paired_hl`, the method under test):
  `paired_benchmark.py --pairs 10 --warmup 2`, whole-process wall time. A claim when
  the 95% Hodges-Lehmann interval excludes 0%.
- Paired benchmark, median (`paired`, the old rule): the same runs, a claim when
  the exact interval for the median excludes 0%. Reported, not ranked, because it
  shares its runs with `paired_hl`.
- hyperfine 1.19.0: `hyperfine -N --warmup 2 --runs 10`, baseline first; a claim
  when its `scripts/welch_ttest.py` (v1.19.0) gives p below 0.05.
- pyperf 2.11.0: `pyperf command -p 12 -n 1 -w 0 -l 1` for each build, baseline
  first, then the significance check behind `compare_to`.

A claim is "slower" or "faster" by the sign of each method's estimate. Inside each
experiment the three runs (paired, hyperfine, pyperf) go in a random order, and the
conditions follow a random schedule.

## Builds and workload

- Baseline: `main` at `977a5d1`, Release build, ONNX Runtime 1.30.0 (NuGet package),
  one thread, GCC on Linux x86-64.
- Null: a byte-identical copy of the baseline binary.
- Small slowdown: the same source with the busy loop from
  [`tools/busy_loop_patch.py`](tools/busy_loop_patch.py), 520,000 iterations per
  frame (`-DASL_BUSY_ITERS=520000ULL`).
- Large slowdown: the same, 1,170,000 iterations per frame.
- The iteration counts were set on this host, before any experiment, so that the
  loop adds about 4% and 9% to a run, close to the true sizes in the first test
  (3.7% and 8.7%). A separate timing of the loop alone gave 52 ms per million
  iterations over 27 frames, against a run of about 0.72 s.
- Workload: the open synthetic workload, `make_open_workload.py --frames 27`
  (manifest SHA-256 `41222165...1fbc`, the same as before), and the pinned
  MobileNetV2 (`c0c3f76d...2ad5`).

Experiments: 40 null, 25 small, 25 large. Seed 20261218. One smoke experiment with
`--seed 1` may be run to check the script; it is not part of the result.

## Measures

- False claims: null experiments in which a method claims any change.
- Detection: in each slowdown condition, the share of experiments with a correct
  "slower" claim. A "faster" claim there is a wrong-direction error.
- The true size of each slowdown is reported as the ratio of median run times,
  pooled over all methods' runs.

## Rank and decision

Same rule as the first test. Methods with at most 2 false claims in 40 null
experiments come first, ordered by mean detection over the two slowdowns; the rest
follow, ordered by false claims. The order by detection alone is also reported.

- Fix works: `paired_hl` ranks first.
- Fix partly works: `paired_hl` stays within 2 false claims and detects more than
  the old rule on the same runs, but does not rank first.
- Fix fails: `paired_hl` makes more than 2 false claims, or detects no more than
  the old rule.

If the fix works, the tool's claim rule for small numbers of pairs moves to the
signed-rank interval, and the README says which rule each earlier result used.
Earlier results used 40 pairs and changes of 12% to 80%; both intervals excluded 0%
by a wide margin there, so none of them changes.

## What this cannot show

One cloud host (4 vCPU, not isolated), and not the host of the first test: a spot
check of 12 runs per build here gave a spread of about 3% to 5% (coefficient of
variation), against about 10% before. Every method should find more here, so only
the ranks inside this retest compare, not its counts with the first test's. One
workload, two planted sizes, 10 measured runs per build. The busy loop stands in
for a real code change. With 40 null experiments, a false-claim rate is known only
to within about 7 points.
