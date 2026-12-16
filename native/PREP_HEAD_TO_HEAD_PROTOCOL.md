# Protocol: image preparation against OpenCV and torchvision

Fixed on 16 December 2026, before the comparison was run. The harness,
[`tools/prep_head_to_head.py`](tools/prep_head_to_head.py) with
[`tools/prep_timing.cpp`](tools/prep_timing.cpp), is committed with this file.
It was tried on 3 and 4 frames on a busy host to check that it runs; that output
is not a result and is not reported.

## Question

On the same real driving frames, is this project's image preparation
(`asl-rgb-bilinear-v1`, see [PREPROCESSING.md](PREPROCESSING.md)) faster or
slower than the same steps written with OpenCV or torchvision, and do their
outputs match it exactly?

Earlier speed results compared this project only with its own older code. Common
libraries are the comparison a reader would ask for first.

## What is compared

Every method takes the same decoded RGB8 frame in memory and returns a float32
`[3, 224, 224]` tensor: direct bilinear resize to 224 by 224 (no antialiasing,
half-pixel centres), divide by 255, ImageNet mean and standard deviation. Decoding
is not timed. Each runs on one thread.

1. **This project:** `preprocess_rgb` from `asl_replay_core`, Release build
   (`-O3`), timed in process by `asl_prep_timing`.
2. **OpenCV, 8-bit resize:** `cv2.resize(..., INTER_LINEAR)` on the 8-bit frame,
   then NumPy normalization. This is how most pipelines call it.
3. **OpenCV, float resize:** the same on the frame converted to float32 first.
4. **torchvision v2, 8-bit resize:** `v2.Resize((224, 224), BILINEAR,
   antialias=False)` on the uint8 tensor, then `v2.ToDtype(float32, scale=True)`
   and `v2.Normalize`.
5. **torchvision v2, float resize:** the same resize on a float32 tensor, then
   divide by 255 and `v2.Normalize`.
6. **OpenCV C++, 8-bit and float resize:** methods 2 and 3 written in C++
   ([`tools/prep_timing_opencv.cpp`](tools/prep_timing_opencv.cpp), `-O3`),
   timed in process like method 1, so OpenCV is also measured without Python.

Library versions are those installed when the run starts (latest available:
OpenCV from PyPI for Python, the Ubuntu 24.04 package for C++, torch and
torchvision CPU builds) and are recorded in the result. The Python methods are
timed from Python, which adds call overhead, as real use of them does.

## Data and host

KITTI raw `2011_09_26_drive_0001_sync`, left colour camera, all 108 frames
(1242 by 375), the recording of the earlier KITTI results (archive SHA-256
`7827a821...8458`). Not redistributed (CC BY-NC-SA 3.0). Host: the 4-vCPU
x86-64 cloud container used for the earlier KITTI rerun, with no other job
running.

## Procedure

Five rounds; in each, every method (seven in all) runs once, in an order shuffled with seed
20261216. Each run makes 3 untimed calls per frame, then 10 timed calls. A
frame's time for a method is the median of its 50 timed calls. Every run's
output must equal that method's output in the other rounds, or the run stops.

## Measures

1. **Speed.** For each method, its time divided by this project's, per frame;
   summarized as the geometric mean over the 108 frames, with a 95% interval from
   2,000 bootstrap draws of frames (seed 20261216). A method is shown faster or
   slower when the interval excludes 1.
2. **Identity.** For each method: frames whose output is bit-identical to this
   project's; frames bit-identical to the contract computed in float64 (a NumPy
   version of `tests/preprocess_reference.py`); frames within 1e-6 of it (the
   contract's tolerance); and the largest absolute difference from each.
3. **Rank.** Methods ordered by speed, and separately among the methods within
   1e-6 of the contract on all 108 frames.

The claim "fastest image preparation with exact outputs" is made only if this
project ranks first among the methods that meet the contract. If a library is
faster, that is reported as the result, with how far its outputs differ.

## What this cannot show

One host, one frame size and one output size. The Python and C++ OpenCV methods
use different OpenCV versions, as a user of each would get. A library output that differs from this contract is not
wrong: it follows a different rounding. The comparison says nothing about
decoding, inference or whole-pipeline time.
