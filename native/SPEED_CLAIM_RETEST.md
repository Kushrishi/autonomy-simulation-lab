# Speed claims, retest with a signed-rank interval

Result of the plan in [SPEED_CLAIM_RETEST_PROTOCOL.md](SPEED_CLAIM_RETEST_PROTOCOL.md),
pushed (commit `c28ef88`) before the run. Run on 18 December 2026 on one 4-core cloud
host. Data: [speed-claim-retest.json](../docs/assets/paired-benchmark/speed-claim-retest.json)
(every experiment's claims, estimates and, for the paired runs, each pair's log ratio).

## Result

Claims per method, 12 executions of each build:

| Condition | Experiments | Paired, signed-rank (tested) | Paired, median (old rule, same runs) | hyperfine (Welch t-test) | pyperf |
| --- | --- | --- | --- | --- | --- |
| Identical builds: any claim | 40 | 5 (3 slower, 2 faster) | 3 (2 slower, 1 faster) | 9 (4 slower, 5 faster) | 8 (2 slower, 6 faster) |
| Small slowdown: "slower" | 25 | 19 | 15 | 16 | 13 |
| Large slowdown: "slower" | 25 | 22 | 21 | 21 | 22 |

No method claimed "faster" for a slowdown. Pooled over all methods' runs, the
small and large slowdown builds took 4.6% and 9.1% longer than the baseline, and the
identical copy 0.6% less. All methods estimated the slowdowns close to these sizes
(medians 4.6% to 4.9% and 7.5% to 9.3%).

## Decision

**The fix fails by the plan's rule.** The signed-rank reading made 5 false claims in
40 identical-build experiments, more than the 2 the plan allows, so the tool keeps
its median rule. It did find more slowdowns than the median rule on the same runs
(41 of 50 against 36).

## Rank

No method stayed within 2 false claims on this host, so by the plan's rule all three
are ordered by false claims: the paired benchmark with the signed-rank interval
first (5), pyperf second (8), hyperfine third (9). By detection alone the paired
benchmark with the signed-rank interval is also first (41 of 50), then hyperfine
(37) and pyperf (35). It ranks first only because every method broke the
false-claim limit, so this is not a clean win. The old median rule, which shares
its runs and is not ranked, made 3 false claims.

## What this means

On this host every method called changes between identical builds too often. The
host's speed drifted during the run: the baseline's median run took about 0.70 s in
the first experiments and about 0.58 s in the last. The paired design cancels slow
drift between the two builds better than running all of one build then all of the
other, which may be why both paired readings made fewer false claims than the
t-tests, but this run cannot show that. The first comparison, on a noisier host
(about 10% spread against 4.6% here), had far fewer false claims for every method,
so a false-claim rate measured on one host does not carry to another.

For a small change measured with 10 pairs, no method here kept its false claims
within 5%. The tool's results on real changes use 40 pairs and changes of 12% to 80%;
this test does not cover that setting.

## Limits

One host, one 27-frame workload, two planted sizes and 10 measured runs per build.
The slowdowns are busy loops in a copy of the source. With 40 identical-build
experiments, each false-claim rate is known only to within about 7 to 10 points, so
5 against 8 or 9 is not a meaningful gap on its own. The cloud machine restarted
during experiment 25; the run resumed there with the same seed and schedule.
Experiments 0 to 24 were kept, and the unfinished experiment 25 was run again from
its start.
