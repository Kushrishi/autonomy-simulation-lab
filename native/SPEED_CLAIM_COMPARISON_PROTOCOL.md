# Speed claims against hyperfine and pyperf: protocol

Fixed on 16 December 2026, before the comparison was run. Script:
[`tools/speed_claim_comparison.py`](tools/speed_claim_comparison.py).

## Question

The replay tool's speed results rest on its [paired benchmark](PAIRED_BENCHMARK.md):
randomized, balanced pairs of runs and an exact interval for the median ratio. Is
that more reliable than the two benchmarking tools people most often use to compare
two programs, hyperfine and pyperf, with the same number of runs? Reliable means two
things: it should not claim a speed change between two identical builds, and it
should find a real slowdown.

## Methods

Each experiment compares the current `main` build with one other build. Every
method gets 12 executions of each build.

- Paired benchmark: `paired_benchmark.py --pairs 10 --warmup 2`, whole-process wall
  time. A claim when the exact interval excludes 0%.
- hyperfine 1.19.0: `hyperfine -N --warmup 2 --runs 10`, baseline command first, as
  in its documentation. hyperfine itself makes no significance claim; its own
  `scripts/welch_ttest.py` (Welch t-test) does, so a claim is p below 0.05.
- pyperf 2.11.0: `pyperf command -p 12 -n 1 -w 0 -l 1` for each build, baseline
  first, then the significance check behind `pyperf compare_to` (a two-sample
  t-test at 95%). One value per process, because each value is a whole process.

A claim is "slower" or "faster" by the sign of each method's estimate. Inside each
experiment the three methods run in a random order, so they share the host's
conditions, and the conditions are interleaved in a random schedule.

## Builds and workload

- Baseline: `main` at `aa0a344`, Release build, ONNX Runtime 1.30.0, one thread.
- Null: a byte-identical copy of the baseline binary.
- Small slowdown: the same source with a fixed busy loop of 3.6 million iterations
  added to each frame after preprocessing (about 5% of the run on this host).
- Large slowdown: the same, 7.2 million iterations (about 10%).
- The busy loop changes no output, which the paired benchmark's parity gate checks
  on every run. It is added only in a copy of the source made for this test and is
  not part of the tool.
- Workload: the open synthetic workload with 27 frames
  (`make_open_workload.py --frames 27`, manifest SHA-256 `41222165...1fbc`) and the
  pinned MobileNetV2 (`c0c3f76d...2ad5`). About one second per run on this host.

Experiments: 40 null, 25 small, 25 large. Seed 20261216. The true size of each
slowdown is reported afterwards as the ratio of median run times, pooled over all
three methods' runs.

## Measures

- False claims: the share of null experiments in which a method claims any change.
- Detection: in each slowdown condition, the share of experiments with a correct
  "slower" claim. A "faster" claim there counts as a wrong-direction error.

## Rank

The ranking keeps methods with at most 2 false claims in 40 null experiments (5%),
then orders them by mean detection over the two slowdowns. Methods with more false
claims come after, ordered by their false-claim count. The order by detection
alone is also reported.

## What this cannot show

One cloud host (4 vCPU, not isolated), one workload, two planted slowdown sizes,
and 10 measured runs per build. More runs would make every method more sensitive,
and a quieter host would make them all look better. The busy loop is a stand-in for
a real code change. With 40 null experiments, a false-claim rate is known only to
within about 7 points. One smoke experiment with another seed (`--seed 1`) was run
to check the script; in it hyperfine claimed a difference between the identical
builds and the other two did not. That experiment is not part of the result.

## Run note

Added after the run. The run stopped after 7 of 90 experiments on 16 December 2026,
when the project was briefly paused, and resumed about 15 minutes later from
experiment 8 with the same seed and schedule. Result:
[SPEED_CLAIM_COMPARISON.md](SPEED_CLAIM_COMPARISON.md).
