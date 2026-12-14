# How far to trust Navigation & Replay

**Faster image processing for recorded driving data, checked to give identical results.**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [How much faster is image preprocessing on a real driving recording?](#preprocessing-speed) | Shown | Level 2, development data |
| [How much faster is the whole run?](#whole-run-speed) | Shown | Level 2, development data |
| [Could host noise explain the speed-up?](#untouched-stage) | Shown | Level 2, development data |
| [Can anyone rerun it without the licensed driving data?](#open-workload) | Shown | Level 1, simulated |

**Next check:** Repeat the 40-pair benchmark on Apple silicon and on a second driving recording, run by someone other than the author.

<a id="preprocessing-speed"></a>

## How much faster is image preprocessing on a real driving recording?

**Shown.** About 80% less time, faster in all 40 pairs of runs, with bit-identical model outputs in every run.

| | |
| --- | --- |
| Number | 80.1 %: median reduction in preprocessing time, new code against the original, 40 randomized pairs |
| Uncertainty | 95% interval: 78.8 to 80.8 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): KITTI drive 0001, 108 camera frames, a recording also used in earlier measurements of this project; one 4-core cloud host. Plan not fixed in advance. |
| Does not show | One host, one model (MobileNetV2), one recording. Apple silicon and other machines are untested. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="whole-run-speed"></a>

## How much faster is the whole run?

**Shown.** About 13% less time, because preprocessing is only part of the run.

| | |
| --- | --- |
| Number | 13.0 %: median reduction in whole-process time, 40 randomized pairs |
| Uncertainty | 95% interval: 10.2 to 15.1 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): the same KITTI recording and host. Plan not fixed in advance. |
| Does not show | Whole-run gains depend on the model and machine. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="untouched-stage"></a>

## Could host noise explain the speed-up?

**Shown.** Unlikely. Image decoding, which the change does not touch, showed no measurable change in the same runs.

| | |
| --- | --- |
| Number | 0.4 %: median change in decoding time, a stage the change does not touch |
| Uncertainty | 95% interval: −0.9 to 1.6 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): the same 40 pairs. Plan not fixed in advance. |
| Does not show | Rules out large drift during the runs, not every kind of host effect. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="open-workload"></a>

## Can anyone rerun it without the licensed driving data?

**Shown.** Yes. An open synthetic workload at the same image size gives the same preprocessing gain.

| | |
| --- | --- |
| Number | 79.4 %: median reduction in preprocessing time on 108 synthetic frames, 40 randomized pairs |
| Uncertainty | 95% interval: 79.3 to 79.7 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): 108 generated 1242 by 375 pixel frames (make_open_workload.py). Plan not fixed in advance. |
| Does not show | Synthetic images only stand in for timing, not for content. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out data:** real data from the same source, kept aside until the method was fixed.
4. **Independent data:** real data from a different source, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
