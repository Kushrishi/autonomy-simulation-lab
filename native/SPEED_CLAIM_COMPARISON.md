# Speed claims against hyperfine and pyperf

Result of the plan in [SPEED_CLAIM_COMPARISON_PROTOCOL.md](SPEED_CLAIM_COMPARISON_PROTOCOL.md),
fixed and merged before the run. Run on 16 December 2026 on one 4-core cloud host.
Data: [speed-claim-comparison.json](../docs/assets/paired-benchmark/speed-claim-comparison.json)
(every experiment's claims and estimates).

The run stopped after 7 of 90 experiments, when the project was briefly paused, and
resumed about 15 minutes later from experiment 8 with the same seed and schedule.
No experiment was repeated or dropped.

## Result

Claims per method, with 12 executions of each build:

| Condition | Experiments | Paired benchmark | hyperfine (Welch t-test) | pyperf |
| --- | --- | --- | --- | --- |
| Identical builds: any claim | 40 | 1 (1 faster) | 4 (3 faster, 1 slower) | 2 (1 faster, 1 slower) |
| Small slowdown: "slower" | 25 | 1 | 3 (and 1 "faster") | 0 |
| Large slowdown: "slower" | 25 | 2 | 12 | 9 |

Pooled over all methods' runs, the median run time of the small and large slowdown
builds was 3.7% and 8.7% longer than the baseline's, and the identical copy's was
0.4% shorter. All three methods estimated the slowdowns at about these sizes
(median estimates 3.1% to 3.9% and 6.2% to 7.9%); they differ in when they call a
change.

## Rank

By the plan's rule, the paired benchmark is second of three. Two methods made at
most 2 false claims in 40 identical-build experiments: the paired benchmark (1) and
pyperf (2). Of those two, pyperf found the planted slowdowns more often (0 and 9 of
25, against 1 and 2), so it ranks first. hyperfine with its Welch t-test script made
4 false claims, above the plan's limit, and comes third. Ranked by detection alone,
the order reverses: hyperfine (15 of 50), pyperf (9 of 50), the paired benchmark
(3 of 50).

## What this means

With only 10 pairs, the paired benchmark's exact interval for a median is wide: it
calls a change only when at least 9 of 10 pairs point the same way. On this host,
where the run-to-run spread of one build was about 10% (median coefficient of
variation), that rule almost never fires for a 4% or 9%
slowdown. It also almost never fires by mistake. The t-tests behind hyperfine and
pyperf use every run's size, not only its direction, so they find more, and
hyperfine, which runs all of one build and then all of the other, also claimed more
changes between identical builds.

The project's earlier speed results used 40 pairs for changes of 12% to 80%,
where the interval is much narrower; this test does not cover that setting. For a
small change on a noisy host, 10 pairs of anything are too few, and this method
says so by staying quiet.

## Limits

One host, one 27-frame workload, two planted sizes and 10 measured runs per build.
The slowdowns are busy loops added in a copy of the source, not real code changes.
With 40 identical-build experiments, each false-claim rate is known only to within
about 7 points, so the difference between 1 and 2 false claims is not meaningful
on its own.
