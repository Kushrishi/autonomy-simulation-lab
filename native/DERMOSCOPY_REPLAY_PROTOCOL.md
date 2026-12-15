# Protocol: faster image preparation for a skin-lesion classifier

Fixed on 15 December 2026, before any timing on these images. Results go in
[DERMOSCOPY_REPLAY.md](DERMOSCOPY_REPLAY.md) and must report every measure
below, whatever it shows.

## Question

Does the faster image preparation (PR #39 and PR #64) give a skin-lesion
classifier exactly the same outputs on real dermoscopy images, and how much time
does it save there?

A change to medical image software that leaves every output bit for bit the
same is much easier to accept than one that moves outputs slightly, because the
clinical results measured on the old version still hold. This study checks that
claim on real medical images and a medical model, not driving frames.

## Images and model

- **Images:** HAM10000 (Tschandl, Rosendahl and Kittler, *Scientific Data* 5,
  180161, 2018; CC BY-NC 4.0), from the Zenodo copy, record 7895907. Not committed.
- **Frames:** the first 300 lesions, in image-ID order, of the test split defined
  in Prediction Diff's skin-lesion study (`examples/skin_lesion_update/PROTOCOL.md`
  in Kushrishi/prediction-diff: seed 20261215, one image per lesion). Each JPEG
  is decoded once with Pillow 12.3.0 and saved as an 8-bit RGB PNG, because the
  replay tool reads PNG. The PNG holds exactly the decoded pixels.
- **Model:** that study's version 2 classifier (`candidate.onnx`: the pinned
  MobileNetV2 with a 7-diagnosis output layer), identified by SHA-256 in the
  result. The same image preparation contract, `asl-imagenet-center-v1`, was
  used to train it.

Dermoscopy images here are 600 by 450. After the shortest side goes to 256 the
image is 341 by 256, and the crop keeps 224 of the 341 columns (66%), against
224 of 848 (26%) for KITTI. There is less discarded work to skip, so the saving
in image preparation is expected to be smaller than KITTI's 80%.

## Comparison

Baseline: current `main` with `native/src/preprocess_center.cpp` from `b010ca0`
(before PR #39). Candidate: current `main`. Both built Release on the same host
with ONNX Runtime 1.30.0 CPU, one thread, graph optimization disabled.

`native/tools/paired_benchmark.py`: 2 warm-up runs per arm, 40 randomized,
balanced pairs, seed 301. Every run must reproduce the first baseline run's
scores and top indices exactly, or the run is refused.

## Measures

1. **Image preparation time**, summed over the 300 frames: median reduction with
   its exact 95% interval. Called faster only if the whole interval lies above 0%.
2. **Whole run time**, same statistics.
3. **Decode and model time** as negative controls; their intervals should include
   zero.
4. **Output parity across all runs**, from the benchmark's gate.
5. **Tensor parity on every frame:** the image preparation probe of both trees
   must give identical tensors (every printed float equal), and the candidate must
   stay within 1e-6 of the Pillow 12.3.0 reference.

## What this cannot show

One model, one dataset, one host. Equal outputs say nothing about whether the
classifier is accurate; that is Prediction Diff's study. Timing on a shared cloud
host is noisier than on a dedicated machine, which the paired design and the
controls are there to expose.
