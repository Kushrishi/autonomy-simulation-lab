# How far to trust Navigation & Replay

**Can image preparation for a vision model run faster without changing a single output?**

Each result below says what was measured, the number, how uncertain it is, what data it was checked on and what it does not show. Every number is read from the result file that produced it by [`check.py`](check.py), which runs with the tests, so this page cannot drift from the results. Machine-readable version: [`report.json`](report.json). The same format is used in all of Kush Rishi's projects: [kushrishi.com/trust](https://kushrishi.com/trust).

| Question | Answer | Checked on |
| --- | --- | --- |
| [How much faster is image preparation on a real driving recording?](#preprocessing-speed) | Criterion met (criterion set afterwards) | Level 2, development data |
| [How does the image preparation compare with OpenCV and torchvision on the same frames?](#library-comparison) | Criterion met | Level 2, development data |
| [Does the paired benchmark call speed changes more reliably than hyperfine or pyperf with the same number of runs?](#speed-claim-comparison) | Criterion met | Level 1, simulated |
| [Does reading the paired runs with a signed-rank interval fix the paired benchmark's low detection without more false claims?](#speed-claim-retest) | Criterion not met | Level 1, simulated |
| [How much faster is the whole run?](#whole-run-speed) | Criterion met (criterion set afterwards) | Level 2, development data |
| [On real skin-lesion images and a skin-lesion classifier, does the faster image preparation change anything?](#dermoscopy-identical) | Criterion met | Level 4, independent data |
| [How much faster is image preparation on those dermoscopy images?](#dermoscopy-speed) | Criterion met | Level 4, independent data |
| [Could host noise explain the speed-up?](#untouched-stage) | Criterion met (criterion set afterwards) | Level 2, development data |
| [Can anyone rerun it without the licensed driving data?](#open-workload) | Criterion met (criterion set afterwards) | Level 1, simulated |
| [Does the speed-up hold on other kinds of processor?](#other-chips) | Criterion met | Level 1, simulated |
| [Does the 8-bit model give the same answer as the float model where the float model was sure?](#int8-confident-agreement) | Criterion met | Level 3, held-out or reused data |
| [How much faster is inference with the 8-bit model?](#int8-inference-speed) | Criterion met (criterion set afterwards) | Level 2, development data |

**Next check:** Repeat the 40-pair benchmark on real KITTI frames on Apple silicon and on a second driving recording, run by someone other than the author.

<a id="preprocessing-speed"></a>

## How much faster is image preparation on a real driving recording?

**Criterion met (criterion set afterwards).** 80.1% less time, faster in all 40 pairs of runs, with bit-identical model outputs in every run.

| | |
| --- | --- |
| Number | 80.1 %: median reduction in image preparation time, new code against the original, 40 randomized pairs |
| Uncertainty | 95% interval: 78.8 to 80.8 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): KITTI drive 0001, 108 camera frames, a recording also used in earlier measurements of this project; one 4-core cloud host. Plan not fixed in advance. |
| Does not show | One host, one model (MobileNetV2), one recording. Apple silicon and other machines are untested. Compared with its own older code; against OpenCV and torchvision see library-comparison. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="library-comparison"></a>

## How does the image preparation compare with OpenCV and torchvision on the same frames?

**Criterion met.** It is the only one of seven methods whose output matches its contract bit for bit, and faster than the only other one within the contract's tolerance: OpenCV's float path from Python takes 3.8% longer. By speed alone it is fifth of seven: OpenCV's C++ 8-bit resize takes about a third of the time but rounds differently, by up to 0.014.

| | |
| --- | --- |
| Number | 1.038: time of OpenCV's float resize from Python divided by this project's, geometric mean over 108 KITTI frames, one thread |
| Uncertainty | 95% interval: 1.035 to 1.040 (bootstrap over frames, 2,000 draws) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): KITTI drive 0001, 108 frames, the recording of the earlier speed results; one 4-core cloud host. Plan fixed before the result was seen. |
| Does not show | One host, one frame size, one thread. Library versions as installed on 16 December 2026 (OpenCV 5.1 Python, 4.6 C++; torchvision 0.24). Python timings include call overhead. |
| Details | [native/PREP_HEAD_TO_HEAD.md](../native/PREP_HEAD_TO_HEAD.md) |

<a id="speed-claim-comparison"></a>

## Does the paired benchmark call speed changes more reliably than hyperfine or pyperf with the same number of runs?

**Criterion met.** Second of three. It made the fewest false claims between identical builds (1 of 40), but with 10 pairs it found a planted slowdown least often (1 of 25 at about 4%, 2 of 25 at about 9%). pyperf ranks first (2 false claims; 0 and 9 of 25 found). hyperfine with its Welch t-test script found the most (3 and 12 of 25) but made 4 false claims, more than the plan allowed.

| | |
| --- | --- |
| Number | 1: false speed claims between two identical builds, out of 40 experiments |
| Uncertainty | None given: a count out of 40 experiments; the false-claim rate is known only to within about 7 points |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): busy-loop slowdowns planted in copies of the source, 27-frame open synthetic workload, one 4-core cloud host, 12 executions of each build per method. Plan fixed before the result was seen. |
| Does not show | One host, one workload, two planted sizes, 10 measured runs per build. The planted slowdowns are busy loops, not real code changes. The run paused for 15 minutes after 7 of 90 experiments and resumed with the same schedule. |
| Details | [native/SPEED_CLAIM_COMPARISON.md](../native/SPEED_CLAIM_COMPARISON.md) |

<a id="speed-claim-retest"></a>

## Does reading the paired runs with a signed-rank interval fix the paired benchmark's low detection without more false claims?

**Criterion not met.** No, by the plan's rule. On a second host the signed-rank reading found the most planted slowdowns (19 and 22 of 25, against 15 and 21 for the old rule on the same runs) but made 5 false claims in 40 identical-build experiments, above the plan's limit of 2. Every method broke that limit on this host (pyperf 8, hyperfine 9), so it ranks first of three only by having the fewest. The tool keeps its median rule.

| | |
| --- | --- |
| Number | 5: false speed claims between two identical builds, out of 40 experiments |
| Uncertainty | None given: a count out of 40 experiments; the false-claim rate is known only to within about 7 to 10 points |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): busy-loop slowdowns of about 4.6% and 9.1% planted in copies of the source, 27-frame open synthetic workload, one 4-core cloud host, 12 executions of each build per method. Plan fixed before the result was seen. |
| Does not show | One host, one workload, two planted sizes, 10 measured runs per build. The host's speed drifted during the run, and every method made more false claims than on the first test's host. The machine restarted during experiment 25 and the run resumed with the same schedule. |
| Details | [native/SPEED_CLAIM_RETEST.md](../native/SPEED_CLAIM_RETEST.md) |

<a id="whole-run-speed"></a>

## How much faster is the whole run?

**Criterion met (criterion set afterwards).** 13.0% less time, because image preparation is only part of the run.

| | |
| --- | --- |
| Number | 13.0 %: median reduction in whole-process time, 40 randomized pairs |
| Uncertainty | 95% interval: 10.2 to 15.1 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): the same KITTI recording and host. Plan not fixed in advance. |
| Does not show | Whole-run gains depend on the model and machine. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="dermoscopy-identical"></a>

## On real skin-lesion images and a skin-lesion classifier, does the faster image preparation change anything?

**Criterion met.** No. On 300 dermoscopy images the old and new code produced identical tensors for every image, and the classifier's outputs were identical in all 80 measured runs.

| | |
| --- | --- |
| Number | 300 images: dermoscopy images whose prepared tensor was identical between old and new code, out of 300 |
| Uncertainty | None given: a count of images checked, not an estimate |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): HAM10000 dermoscopy (Zenodo 7895907), 300 test-split lesions, never used while developing the code; Prediction Diff's version 2 skin-lesion classifier. Plan fixed before the result was seen. |
| Does not show | Identical outputs say nothing about whether the classifier is accurate. One model and one host. |
| Details | [native/DERMOSCOPY_REPLAY.md](../native/DERMOSCOPY_REPLAY.md) |

<a id="dermoscopy-speed"></a>

## How much faster is image preparation on those dermoscopy images?

**Criterion met.** About 58% less time, faster in all 40 pairs of runs. Less than on driving frames, as predicted, because these images are closer to square and less is cropped away.

| | |
| --- | --- |
| Number | 58.2 %: median reduction in image preparation time, new code against the original, 40 randomized pairs |
| Uncertainty | 95% interval: 57.8 to 58.3 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 4 of 5, independent data (real data from a different source that no earlier test had examined, kept aside until the method was fixed): the same 300 dermoscopy images; one 4-core cloud host. Plan fixed before the result was seen. |
| Does not show | One host and one model. The model-stage control moved by about 1%, so the whole-run saving may be slightly overstated. |
| Details | [native/DERMOSCOPY_REPLAY.md](../native/DERMOSCOPY_REPLAY.md) |

<a id="untouched-stage"></a>

## Could host noise explain the speed-up?

**Criterion met (criterion set afterwards).** Unlikely. Image decoding, which the change does not touch, showed no measurable change in the same runs.

| | |
| --- | --- |
| Number | 0.4 %: median change in decoding time, a stage the change does not touch |
| Uncertainty | 95% interval: −0.9 to 1.6 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): the same 40 pairs. Plan not fixed in advance. |
| Does not show | Rules out large drift during the runs, not every kind of host effect. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="open-workload"></a>

## Can anyone rerun it without the licensed driving data?

**Criterion met (criterion set afterwards).** Yes. An open synthetic workload at the same image size gives the same image preparation gain.

| | |
| --- | --- |
| Number | 79.4 %: median reduction in image preparation time on 108 synthetic frames, 40 randomized pairs |
| Uncertainty | 95% interval: 79.3 to 79.7 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): 108 generated 1242 by 375 pixel frames (make_open_workload.py). Plan not fixed in advance. |
| Does not show | Synthetic images only stand in for timing, not for content. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="other-chips"></a>

## Does the speed-up hold on other kinds of processor?

**Criterion met.** Yes. On hosted Apple silicon, Arm Linux and x86-64 Linux runners, image preparation was 78% to 82% faster in all 40 pairs on each, with identical outputs.

| | |
| --- | --- |
| Number | 81.77 %: median reduction in image preparation time on Arm Linux (ubuntu-24.04-arm), 108 synthetic frames, 40 randomized pairs |
| Uncertainty | 95% interval: 81.75 to 81.78 % (exact distribution-free interval for the median of paired runs) |
| Checked on | Level 1 of 5, simulated (the right answer was made by a program): 108 generated 1242 by 375 pixel frames on three GitHub-hosted runners (run 49396536196). Plan fixed before the result was seen. |
| Does not show | Synthetic images and shared virtual machines; the Apple runner's control stages were about ten times noisier than on Linux. |
| Details | [native/PAIRED_BENCHMARK.md](../native/PAIRED_BENCHMARK.md) |

<a id="int8-confident-agreement"></a>

## Does the 8-bit model give the same answer as the float model where the float model was sure?

**Criterion met.** Almost always: 181 of 182 such frames on eight driving recordings not used to build or choose it.

| | |
| --- | --- |
| Number | 99.5 %: share of frames with the same top class, among frames where the float model's top-class probability was at least 0.5 |
| Uncertainty | 95% interval: 97.0 to 100.0 % (exact Clopper-Pearson interval over frames) |
| Checked on | Level 3 of 5, held-out or reused data (real data kept aside until the method was fixed, or data an earlier test had already examined): KITTI drives 0001, 0002, 0005, 0013, 0014, 0017, 0018, 0019 (1,662 frames), kept aside from calibration and recipe choice. Plan fixed before the result was seen. |
| Does not show | Over all frames agreement is 80.7% (78.7 to 82.6), below a 95% limit. Agreement between models, not with ground truth. One ImageNet classifier on one CPU. |
| Details | [native/INT8_FIDELITY.md](../native/INT8_FIDELITY.md) |

<a id="int8-inference-speed"></a>

## How much faster is inference with the 8-bit model?

**Criterion met (criterion set afterwards).** About two thirds less inference time per frame, faster in all 20 paired runs.

| | |
| --- | --- |
| Number | 67.2 %: median per-run reduction in total inference time, 8-bit against float, both at graph optimization extended |
| Uncertainty | 95% interval: 66.2 to 68.5 % (exact order-statistic interval over 20 randomized pairs) |
| Checked on | Level 2 of 5, development data (real data used while building or tuning the method): KITTI drive_0001, 108 frames, one 4-core cloud host. Plan not fixed in advance. |
| Does not show | One host and one ONNX Runtime version; Apple silicon untested. Whole-run wall time fell less: 31.0%. |
| Details | [native/INT8_FIDELITY.md](../native/INT8_FIDELITY.md) |

## Evidence levels

Every project uses these five levels. Higher levels are harder to reach.

1. **Simulated:** the right answer was made by a program.
2. **Development data:** real data used while building or tuning the method.
3. **Held-out or reused data:** real data kept aside until the method was fixed, or data an earlier test had already examined.
4. **Independent data:** real data from a different source that no earlier test had examined, kept aside until the method was fixed.
5. **Outside use:** someone else ran it on their own data.
