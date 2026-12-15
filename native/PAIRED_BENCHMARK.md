# Paired benchmark with exact confidence intervals

The original [case study](CONTROLLED_REPLAY_CASE_STUDY.md) measured the
crop-aware preprocessing change with three matched pairs on one host and a
private KITTI recording, so it could not give a confidence interval or be
rerun by anyone else. This page describes a harness that can, and an open
rerun of that comparison on a second host.

## Harness

`native/tools/paired_benchmark.py BASELINE CANDIDATE MANIFEST MODEL OUTPUT --model-sha SHA`

- **Design.** W warm-up runs per arm are discarded, then N pairs. The order
  inside each pair is randomized from a recorded seed and balanced (half AB,
  half BA), so drift and order effects cannot favour one arm.
- **Parity gate.** Every run must match the first baseline run exactly: scores,
  top-five indices and every identity field. A candidate that changes outputs is
  refused with `failed.json`, because a timing comparison between different
  results is not an optimization result.
- **Unit of analysis.** One pair is one observation. Frames inside a run share a
  process and caches and are not independent, so they are never pooled as if
  they were.
- **Statistics** (`native/tools/paired_stats.py`, standard library only), on
  ln(candidate / baseline) per pair, reported as percent reduction:
  - the median with an exact order-statistic interval (assumes only
    independent pairs);
  - the Hodges-Lehmann estimate with the exact Wilcoxon-inverted interval
    (additionally assumes a symmetric distribution);
  - exact sign-test and Wilcoxon signed-rank p-values.
  The intervals report their achieved coverage (96.2% for 40 pairs at a
  requested 95%). P-values match `scipy.stats` to the last digit in
  `tests/test_paired_stats.py`, which also checks coverage by simulation.
- **Negative controls.** Decode and inference totals are reported with the same
  statistics. A preprocessing-only change should leave them unchanged, so an
  interval that excludes zero there points at host noise or a design problem.
- **Decision rule**, fixed before running: the candidate is called faster only
  if the whole interval lies above 0%.
- **Output.** `OUTPUT/report.json` holds every run and statistic.
  `OUTPUT/trust-report.json` restates the main results (whole run, each stage,
  output parity) in the format shared by all of Kush Rishi's projects
  ([kushrishi.com/trust](https://kushrishi.com/trust)): value, interval with
  level and method, status (`shown` when the interval lies above 0%, `not shown`
  below, `unclear` across it) and limits.

This follows the effect-size-with-interval reporting recommended by
Kalibera and Jones, *Rigorous Benchmarking in Reasonable Time* (ISMM 2013), and
Bulej et al., *Quantifying Performance Changes with Effect Size Confidence
Intervals* (arXiv:2007.10899), with exact rather than bootstrap intervals.

## Open workload

`native/tools/make_open_workload.py OUTPUT` writes 108 deterministic synthetic
1242x375 RGB PNG frames and a manifest (SHA-256
`8282ce585c177fb8c53dc8d5581c0d00020d5fd5785df0669a34c5ff0a47ce0b` with default
arguments). The frames match KITTI raw camera geometry, so the resize and crop
do the same arithmetic as on the private recording. They are not camera images.
PNG decode cost depends on content, so decode timings do not transfer to KITTI.

The model is the pinned ONNX Model Zoo MobileNetV2 (SHA-256 `c0c3f76d...2ad5`,
see [INFERENCE.md](INFERENCE.md)). It can be fetched without an account from
`https://media.githubusercontent.com/media/onnx/models/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx`;
check the hash before use.

## Result: crop-aware preprocessing (PR #39), second host

Baseline is current `main` with `native/src/preprocess_center.cpp` restored to
its state before PR #39; candidate is `main` at `db7c7ba`. Everything else is
identical. 40 pairs, 2 warm-ups per arm, seed 101.

| Measure | Median reduction | Exact 95% CI (96.2%) | Pairs faster |
| --- | --- | --- | --- |
| Preprocessing stage, summed over 108 frames | **55.78%** | 55.40% to 55.95% | 40/40 |
| Whole process (includes startup) | **12.05%** | 10.80% to 13.44% | 39/40 |
| Decode stage (negative control) | 0.65% | -0.41% to 1.36% | 24/40 |
| Inference stage (negative control) | 1.91% | -0.35% to 4.64% | 25/40 |

All 80 measured runs (and 4 warm-ups) reproduced the reference outputs exactly.
Median AB-order and BA-order whole-process reductions were 12.5% and 11.7%.

This agrees with the original three pairs in direction and size for the stage
the change touches (57.5% median there, 55.8% here). The whole-process share is
larger here (12.0% against 8.97%) because the stage is a larger fraction of this
host's run time; whole-process numbers are host-specific.

Environment: Intel Xeon @ 2.30 GHz cloud container (4 vCPU, not isolated or
pinned), Linux x86_64, GCC 13.3.0 Release, ONNX Runtime 1.30.0 CPU, one thread,
graph optimization disabled. Summary, per-run timings and per-pair ratios:
[docs/assets/paired-benchmark/v0v1.json](../docs/assets/paired-benchmark/v0v1.json).

## Result: crop rows and direct normalization (this change)

The second optimization keeps the `asl-imagenet-center-v1` contract and its
outputs bit for bit, and removes three more kinds of discarded work:

1. the horizontal pass now filters only the source rows that the crop's
   vertical kernels read (about 330 of 375 rows for KITTI geometry) instead of
   every row;
2. filter coefficients are built only for the 224 output columns and rows that
   survive the crop, not for the whole 848x256 resize;
3. the final 224 to 224 "resize" inside normalization was an identity bilinear
   resample. With zero interpolation weights it reduces exactly to
   `(v / 255 - mean) / std`, so it is now a 256-entry table per channel built
   with the same double expression.

`tests/test_preprocess_center_parity.cpp` keeps the previous implementation
verbatim and runs both on 120 images (16 fixed shapes including KITTI,
portrait, 1080p and 1x1, 24 random shapes, three pixel patterns each). Both
must reject the same inputs (12 here, from the allocation bound) and produce
`memcmp`-equal float tensors on the other 108, on both CI platforms. A deliberately altered
normalization (single-precision division) fails this test. The Pillow 12.3.0
reference test is unchanged and still passes.

Same host and settings, 40 pairs each:

| Comparison | Measure | Median reduction | Exact 95% CI (96.2%) | Pairs faster |
| --- | --- | --- | --- | --- |
| PR #39 vs this change (seed 102) | Preprocessing stage | **53.96%** | 53.09% to 54.46% | 40/40 |
| | Whole process | **5.15%** | 2.81% to 7.06% | 35/40 |
| | Decode / inference (controls) | -0.25% / 0.06% | -1.22 to 1.14 / -2.71 to 2.69 | 19/40, 20/40 |
| Before PR #39 vs this change (seed 103) | Preprocessing stage | **79.39%** | 79.30% to 79.70% | 40/40 |
| | Whole process | **15.10%** | 14.45% to 16.60% | 40/40 |
| | Decode / inference (controls) | 0.16% / 0.42% | -0.56 to 0.54 / -1.21 to 2.11 | 22/40, 21/40 |

Median preprocessing time over 108 frames fell from 555 ms (before PR #39) to
249 ms (PR #39) to 114 ms (this change), about 1.05 ms per frame. Every measured
run reproduced the reference outputs exactly. Data:
[v1v2.json](../docs/assets/paired-benchmark/v1v2.json) and
[v0v2.json](../docs/assets/paired-benchmark/v0v2.json).

## Result: real KITTI frames, same cloud host

The same three comparisons were rerun on the real recording used by the
original case study: KITTI raw `2011_09_26_drive_0001_sync`, left colour camera,
all 108 frames, imported with `kitti_adapter.py`. The resulting manifest hash
(`54fc829e...8063`) is identical to the original study's, so these are the same
inputs. The archives came from the official KITTI download host
(`2011_09_26_drive_0001_sync.zip` SHA-256 `7827a821...8458`,
`2011_09_26_calib.zip` `e0108cfd...12e0`). They are not redistributed here;
KITTI is CC BY-NC-SA 3.0 (see [ACQUISITION.md](ACQUISITION.md)).

Platform: the same Intel Xeon 2.30 GHz cloud container (Linux x86_64, 4 vCPU,
not isolated), GCC 13.3.0 Release, ONNX Runtime 1.30.0 CPU, one thread. This is
not the original study's host and not Apple silicon. 40 pairs each.

| Comparison | Preprocessing (exact 95% CI) | Whole process (exact 95% CI) | Pairs faster (whole) |
| --- | --- | --- | --- |
| Before PR #39 vs PR #39 (seed 201) | **56.74%** (54.03 to 57.54) | **8.46%** (7.10 to 11.39) | 36/40 |
| PR #39 vs PR #64 (seed 202) | **54.15%** (51.97 to 55.67) | **2.51%** (0.37 to 4.24) | 30/40 |
| Before PR #39 vs PR #64 (seed 203) | **80.11%** (78.82 to 80.80) | **12.98%** (10.25 to 15.12) | 40/40 |

Decode and inference intervals included zero in all three comparisons. Every
measured run reproduced the reference MobileNetV2 outputs exactly. Median
preprocessing over the 108 frames went from about 833 to 375 to 175 ms.

The PR #39 result agrees with the original three-pair study on another host
(57.5% preprocessing, 8.97% whole process): both of its medians lie inside
these intervals. PR #64's whole-process gain on real frames is smaller than on
the synthetic workload (2.5% against 5.2%), because real PNG decode takes a
larger share of each run. Data:
[kitti-v0v1.json](../docs/assets/paired-benchmark/kitti-v0v1.json),
[kitti-v1v2.json](../docs/assets/paired-benchmark/kitti-v1v2.json),
[kitti-v0v2.json](../docs/assets/paired-benchmark/kitti-v0v2.json).

## Cross-host rerun

`.github/workflows/cross-host-benchmark.yml` (run by hand) repeats the
"before PR #39 vs PR #64" comparison on GitHub-hosted Apple silicon
(`macos-15`), Arm Linux (`ubuntu-24.04-arm`) and x86-64 Linux runners, on the
open synthetic workload with the same model, runtime, seed and 40 pairs. Each
host builds both arms itself; the baseline is the candidate tree with
`preprocess_center.cpp` restored from `b010ca0`. Results are pushed to a
`cross-host-results-<run>` branch and land in
`docs/assets/paired-benchmark/cross-host/`. Hosted runners are shared virtual
machines, so their whole-process numbers are noisier than a dedicated host; the
paired, randomized design keeps that noise from favouring either arm.

## Result: Apple silicon (M3 Max), open workload

The same "before PR #39 vs PR #64" comparison, run on a dedicated Apple
silicon laptop instead of a hosted runner, with the steps of the cross-host
workflow done by hand: candidate `cff64e6`, baseline the same tree with
`preprocess_center.cpp` from `b010ca0`, both built Release with Apple clang
21.0.0, ONNX Runtime 1.30.0 `osx-arm64` staged by `prepare_onnxruntime.py`,
the open synthetic workload (manifest SHA-256 `8282ce58...0ce0b`), pinned
MobileNetV2, 40 pairs, 2 warm-ups per arm, seed 101.

| Measure | Median reduction | Exact 95% CI (96.2%) | Pairs faster |
| --- | --- | --- | --- |
| Preprocessing stage, summed over 108 frames | **81.70%** | 81.63% to 81.79% | 40/40 |
| Whole process (includes startup) | **12.80%** | 12.21% to 13.31% | 40/40 |
| Decode stage (negative control) | -0.55% | -1.09% to -0.04% | 13/40 |
| Inference stage (negative control) | -0.69% | -1.11% to 0.02% | 15/40 |

All 80 measured runs (and 4 warm-ups) reproduced the reference outputs exactly.
Median preprocessing over the 108 frames fell from 335 ms to 61 ms (about
0.57 ms per frame); median whole-process wall time fell from 2.02 s to 1.76 s.
AB-order and BA-order whole-process medians were 12.4% and 13.3%.

The preprocessing reduction is close to the x86-64 cloud host's (79.4%, 79.3
to 79.7), so the change carries over to Arm and Apple clang. The decode
control's interval just excludes zero: the candidate was about 0.5% slower at
PNG decode, which it does not touch. By the rule above that points at host
noise. A 0.5% shift is small next to the 82% effect, but it is reported rather
than explained away. Likely causes are thermal or frequency changes on an
unisolated laptop and the different memory layout of the two binaries; this
run cannot tell them apart.

Environment: MacBook Pro, Apple M3 Max (10 performance + 4 efficiency cores),
36 GB, macOS 26.6.2, on AC power, other apps open, no core pinning (macOS does
not offer it). ONNX Runtime CPU, one thread, graph optimization disabled.
Data: [cross-host/osx-arm64-m3-max.json](../docs/assets/paired-benchmark/cross-host/osx-arm64-m3-max.json).

## Result: hosted Apple silicon, Arm and x86-64 runners

The cross-host workflow above, run once on all three GitHub-hosted runners
(run 49396536196, candidate `ce8c00c`, baseline the same tree with
`preprocess_center.cpp` from `b010ca0`). Each host built both arms itself,
staged ONNX Runtime 1.30.0 for its platform and ran the open workload with
40 pairs, 2 warm-ups per arm and seed 101. The comparison and the decision
rule were merged before the run.

| Host | Preprocessing, median reduction (exact 95% CI) | Whole process | Decode (control) | Inference (control) |
| --- | --- | --- | --- | --- |
| `macos-15` (Apple silicon, 3 cores) | **82.47%** (81.52 to 83.70), 40/40 | 16.56% (12.92 to 19.84), 40/40 | -1.26% (-4.07 to 1.48) | -2.86% (-5.25 to 2.25) |
| `ubuntu-24.04-arm` (Arm, 4 cores) | **81.77%** (81.75 to 81.78), 40/40 | 17.45% (17.38 to 17.55), 40/40 | 0.09% (-0.01 to 0.15) | 0.23% (0.11 to 0.37) |
| `ubuntu-latest` (x86-64, 4 cores) | **78.49%** (78.38 to 78.56), 40/40 | 16.23% (16.05 to 16.44), 40/40 | 0.04% (-0.16 to 0.24) | 0.30% (-0.08 to 0.85) |

All 240 measured runs reproduced the reference outputs exactly. On every host
the candidate prepared images faster in all 40 pairs, and AB-order and
BA-order medians agreed (the largest gap, 18.3% against 14.5% whole-process on
the macOS runner, is on the noisiest host).

The Apple runner is a shared virtual machine and its controls are about ten
times wider than on Linux, but its preprocessing result matches the dedicated
M3 Max laptop above (81.70%). On Arm Linux the inference control's interval
just excludes zero, with the candidate 0.2% faster at a stage it does not
change. As with the laptop's decode control, that is read as host noise or
binary layout and reported, not explained away; it is about 1/400 of the
preprocessing effect.

Data: [cross-host/osx-arm64.json](../docs/assets/paired-benchmark/cross-host/osx-arm64.json),
[linux-arm64.json](../docs/assets/paired-benchmark/cross-host/linux-arm64.json),
[linux-x64.json](../docs/assets/paired-benchmark/cross-host/linux-x64.json).

## Limits

- Five hosts (two dedicated, three GitHub-hosted), two compilers and two CPU
  architectures for the open workload; real KITTI frames on one x86-64 host only. The intervals cover repeated runs of each setup, not
  other machines or recordings.
- Every run used the author's own setup or workflow; no independent rerun yet.
- The container was not CPU-isolated. Randomized balanced ordering keeps noise
  from favouring either arm but does not remove it.
- No accuracy, safety or perception-quality claim; outputs are only checked to
  be identical.

## Reproduce

```bash
python3 native/tools/prepare_onnxruntime.py ort.nupkg linux-x64 /tmp/ort
cmake -S native -B build-candidate -DCMAKE_BUILD_TYPE=Release -DASL_ONNXRUNTIME_ROOT=/tmp/ort
cmake --build build-candidate
# build the baseline the same way from a tree with the older preprocess_center.cpp
python3 native/tools/make_open_workload.py /tmp/workload
python3 native/tools/paired_benchmark.py build-baseline/asl-replay build-candidate/asl-replay \
  /tmp/workload/manifest.tsv mobilenetv2-12.onnx /tmp/evidence \
  --model-sha c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5 \
  --pairs 40 --warmup 2 --seed 101
```
