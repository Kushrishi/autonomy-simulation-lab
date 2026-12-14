# An 8-bit model, and how far to trust it

Navigation & Replay can now run an 8-bit (INT8) version of the camera model and
measure how much that changes the answers on real recordings. The question is the
one every team asks before shipping a quantized model: it is faster, but which
outputs moved, and can we tell in advance which frames to check?

## Result

Tested once on eight KITTI drives (1,662 frames) that were not used to build or
choose the 8-bit model.

| | Float model | 8-bit model |
| --- | --- | --- |
| File size | 13.96 MB | 3.83 MB |
| Inference per frame (median) | 17.65 ms | 5.63 ms |
| Same top class as float, all frames | | 80.7% (78.7 to 82.6) |
| Same top class, frames the float model was sure of (182) | | 99.5% (97.0 to 100.0) |
| Top-5 classes shared (mean) | | 4.1 of 5 |

Ranges are exact 95% Clopper-Pearson intervals.

**Speed, paired benchmark.** On KITTI drive_0001 (108 frames), 20 randomized
float/INT8 pairs on one 4-core cloud host, both at graph optimization `extended`:
inference time fell 67.2% (95% CI 66.2 to 68.5), total per-frame work 34.0%
(33.3 to 36.7) and whole-process wall time 31.0% (29.1 to 33.3). INT8 was faster in
all 20 pairs. Decode and preprocessing did not change. Every run reproduced its own
arm's reference outputs exactly.

**Which frames changed.** The float model is unsure on most road frames (median
top-class probability 0.18), and the 8-bit model mostly swaps between near-equal
classes there. Ranking frames by the float model's margin between its top two
classes finds changed frames well (AUROC 0.83): the least sure tenth of frames
holds 91 of the 321 changes. On frames the float model was sure of, one in 182
changed.

So the honest summary is: 3.1 times faster inference and 3.6 times smaller, with
near-identical answers where the float model was confident, and a ranked list of
frames to check where it was not. It does **not** meet a 95% agreement limit over
all frames; the report marks that limit as shown violated.

## What this does not show

- Agreement is between the two models, not with ground truth. KITTI raw frames have
  no ImageNet labels, and MobileNetV2 is an ImageNet classifier, not a driving model.
- One model, one CPU, one ONNX Runtime version (1.29.0). Apple silicon and GPUs are
  untested.
- The recipe was chosen before comparing alternatives. On the validation drives
  (0020, 0022) four other recipes were tried afterwards (min-max, entropy, keeping
  the first and last layer in float, keeping depthwise layers in float). None was
  clearly better (72.0% to 76.0% against 74.8%), so the tested model stands. Those
  results are in [validation-variants.json](../docs/assets/int8/validation-variants.json).

## How it was done

1. **Calibrate.** `native/tools/quantize_int8.py` upgrades the model to opset 13,
   then runs ONNX Runtime static quantization: weights as signed 8-bit per output
   channel, activations as unsigned 8-bit per tensor, ranges from 100 frames of
   drives 0011 and 0015 (percentile 99.999). It writes a record with every
   calibration frame's hash.
2. **Choose.** Recipes are compared on drives 0020 and 0022 only.
3. **Test once.** Float and 8-bit results on eight unseen drives go through
   `native/tools/fidelity.py`, which reports agreement with exact intervals, the
   confident-frame check, the frame ranking, and a limit status
   (`--fail-on violation` turns it into a CI gate).
4. **Time it.** `native/tools/paired_benchmark.py --candidate-model` runs the two
   models in randomized pairs and checks each arm against its own reference.

`asl-replay run` now accepts `--graph-optimization extended`; ONNX Runtime needs it
to run the 8-bit model with integer kernels.

| File | What it holds |
| --- | --- |
| [model.json](../docs/assets/int8/model.json) | Model hashes, sizes, settings, calibration frames |
| [fidelity-test.json](../docs/assets/int8/fidelity-test.json) | Test-drive report with every frame |
| [timing-kitti-0001.json](../docs/assets/int8/timing-kitti-0001.json) | Paired timing report |
| [validation-variants.json](../docs/assets/int8/validation-variants.json) | Recipes compared after the test |

## Reproduce

```bash
for d in 0011 0015 0020 0022 0001 0002 0005 0013 0014 0017 0018 0019; do
  python3 native/tools/camera_manifest.py kitti/2011_09_26/2011_09_26_drive_${d}_sync
done
python3 native/tools/quantize_int8.py mobilenetv2-12.onnx \
  kitti/2011_09_26/2011_09_26_drive_0011_sync/asl-camera-manifest.tsv \
  kitti/2011_09_26/2011_09_26_drive_0015_sync/asl-camera-manifest.tsv \
  --out mobilenetv2-12-int8.onnx
# for each test drive, run both models
asl-replay run DRIVE/asl-camera-manifest.tsv --model mobilenetv2-12.onnx --model-sha c0c3f76d... \
  --graph-optimization extended --out DRIVE-float.jsonl
asl-replay run DRIVE/asl-camera-manifest.tsv --model mobilenetv2-12-int8.onnx --model-sha 4ff7e7ae... \
  --graph-optimization extended --out DRIVE-int8.jsonl
python3 native/tools/fidelity.py 0001-float.jsonl 0001-int8.jsonl 0002-float.jsonl 0002-int8.jsonl ... \
  --min-agreement 0.95 --json fidelity.json
```

Quantization depends on the ONNX Runtime version; the model hash above was made
with 1.29.0.
