# Faster image preparation for a skin-lesion classifier

Result of the study fixed in [DERMOSCOPY_REPLAY_PROTOCOL.md](DERMOSCOPY_REPLAY_PROTOCOL.md)
(merged in #84 before any timing).

**Short answer:** on 300 real dermoscopy images, the new image preparation code
gave the skin-lesion classifier exactly the same outputs as the original code in
every run, and took 58.2% less time (95% interval 57.8 to 58.3).

## Why this matters

A change to medical image software that moves outputs even slightly raises the
question of whether the clinical results measured on the old version still hold.
A change that leaves every output bit for bit the same does not. This study checks
that the speedup developed on driving frames keeps that property on real medical
images and a medical model, which the code never saw during development. It is a
software engineering check, not a clinical evaluation.

## Setup

- **Images:** HAM10000 dermoscopy (Tschandl, Rosendahl and Kittler, 2018; CC BY-NC
  4.0, Zenodo record 7895907, not redistributed). The first 300 lesions, in image-ID
  order, of the test split from Prediction Diff's skin-lesion study, each 600 by 450,
  decoded once with Pillow 12.3.0 and saved as PNG by
  [`tools/dermoscopy_frames.py`](tools/dermoscopy_frames.py). Manifest SHA-256
  `a49bdbd8...647d5`.
- **Model:** that study's version 2 classifier (MobileNetV2 features with a
  7-diagnosis output layer, SHA-256 `5a90d5aa...05a1`), trained with the same image
  preparation contract, `asl-imagenet-center-v1`.
- **Comparison:** the original code (`preprocess_center.cpp` from `b010ca0`, before
  PR #39) against current `main` (PR #39 and #64). Both Release builds, ONNX Runtime
  1.30.0 CPU, one thread, on the same 4-core Intel Xeon cloud container (GCC 13.3.0).
  40 randomized, balanced pairs after 2 warm-ups per arm, seed 301.

## Results

**Outputs.** All 80 measured runs (and 4 warm-ups) reproduced the first run's
scores and top diagnoses exactly. Separately, [`tools/tensor_parity.py`](tools/tensor_parity.py)
ran both builds' image preparation on all 300 images: the tensors were identical
for every image, and the largest difference from the Pillow 12.3.0 reference was
5.0e-9, inside the 1e-6 contract.

| Measure | Median reduction | Exact 95% interval (96.2%) | Pairs faster |
| --- | --- | --- | --- |
| Image preparation, summed over 300 images | **58.2%** | 57.8% to 58.3% | 40/40 |
| Whole run (includes startup) | **7.8%** | 6.9% to 8.5% | 40/40 |
| Decode (control) | 0.5% | -0.03% to 1.1% | 26/40 |
| Model (control) | 1.1% | 0.3% to 1.7% | 27/40 |

Median image preparation fell from 4.23 to 1.77 ms per image. Decode took about
9.6 ms and the model about 17.0 ms per image in both versions, so image
preparation was a small share of each run, and the whole-run saving is modest.

**The model control moved.** Its interval, 0.3% to 1.7%, does not include zero,
although the change does not touch the model stage. The effect is small (about
0.13 ms per image) and points at host noise or a cache effect of running less code
before the model. It means the whole-run figure may be overstated by about one
point. The image preparation result is far larger than this and is not affected.

**As predicted, the saving is smaller than on driving frames** (58.2% against
80.1% on KITTI). A 600 by 450 image resized to 341 by 256 keeps 224 of 341
columns after the crop, so there is less discarded work to skip than in a wide
KITTI frame, where 224 of 848 columns survive.

AB-order and BA-order whole-run medians were 7.7% and 7.7%. Data:
[dermoscopy-v0v2.json](../docs/assets/paired-benchmark/dermoscopy-v0v2.json),
[dermoscopy-tensor-parity.json](../docs/assets/paired-benchmark/dermoscopy-tensor-parity.json).

## What this does not show

- Identical outputs say nothing about whether the classifier is accurate. That is
  Prediction Diff's study.
- One model, one dataset, one host. Real deployment hardware is untested.

## Reproduce

```bash
python3 native/tools/dermoscopy_frames.py IMAGES policy.json frames
python3 native/tools/tensor_parity.py BASELINE/asl_preprocess_probe CANDIDATE/asl_preprocess_probe frames/manifest.tsv parity.json
python3 native/tools/paired_benchmark.py BASELINE/asl-replay CANDIDATE/asl-replay \
  frames/manifest.tsv candidate.onnx evidence --model-sha 5a90d5aa71f69f6b116460c04e8bec172cfb197059b1db179013df29f3e805a1 \
  --pairs 40 --warmup 2 --seed 301 --timeout 1200
```

`policy.json` and `candidate.onnx` come from Prediction Diff's
`examples/skin_lesion_update.py`. Build the two arms as in
`.github/workflows/cross-host-benchmark.yml`, adding the `asl_preprocess_probe` target.
