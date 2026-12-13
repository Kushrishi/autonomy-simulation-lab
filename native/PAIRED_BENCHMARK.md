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

## Limits

- One host, one compiler and one synthetic workload per result. The interval
  covers repeated runs of this setup, not other machines or recordings.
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
