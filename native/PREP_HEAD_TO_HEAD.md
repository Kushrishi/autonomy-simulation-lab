# Image preparation against OpenCV and torchvision

Result of the plan in [PREP_HEAD_TO_HEAD_PROTOCOL.md](PREP_HEAD_TO_HEAD_PROTOCOL.md),
fixed before the run (merged in #96). Run on 16 December 2026 on the 4-vCPU
x86-64 cloud container, one thread, no other job running. Data:
[prep-head-to-head.json](../docs/assets/paired-benchmark/prep-head-to-head.json).

## Result

Of seven ways to do the same preparation on the 108 KITTI frames, this project's
is the only one whose output matches its contract bit for bit, and the faster of
the two that stay within the contract's 1e-6 tolerance. Four library methods are
faster, by up to three times, but they round differently, by up to 0.018.

| Method | Median ms per frame | Time against this project (95% interval) | Frames bit-identical | Frames within 1e-6 | Largest difference |
| --- | --- | --- | --- | --- | --- |
| OpenCV C++ 4.6, 8-bit resize | 0.42 | 0.338 (0.336 to 0.340) | 0 | 0 | 0.014 |
| OpenCV C++ 4.6, float resize | 0.80 | 0.653 (0.651 to 0.655) | 0 | 0 | 0.00018 |
| torchvision v2 0.24, 8-bit resize | 0.82 | 0.671 (0.668 to 0.674) | 0 | 0 | 0.018 |
| OpenCV Python 5.1, 8-bit resize | 0.89 | 0.724 (0.720 to 0.728) | 0 | 0 | 0.014 |
| This project (`asl-rgb-bilinear-v1`) | 1.23 | 1 | 108 | 108 | 0 |
| OpenCV Python 5.1, float resize | 1.27 | 1.038 (1.035 to 1.040) | 0 | 108 | 7.2e-7 |
| torchvision v2 0.24, float resize | 1.38 | 1.134 (1.126 to 1.144) | 0 | 0 | 0.00022 |

"Largest difference" is from the contract computed in float64; "bit-identical"
counts frames equal to this project's output. Every method gave the same output in
all five rounds.

**Rank.** By speed alone, this project is fifth of seven. Among the methods that
meet the contract, it is first: OpenCV's float path from Python, the only other
one that does, takes 3.8% longer.

## What this means

The 8-bit library paths are fast because they resize in fixed-point integers and
round the result back to 8 bits before normalizing. That is a different contract
from this project's, not an error, and a model trained with one of them would
expect its rounding. This project's case is narrower: when the tensors must be
reproducible exactly, across builds and against a written reference, it is the
only method here that does that, and it is not slower than the one library path
that comes close. When exact reproduction does not matter, OpenCV's C++ 8-bit
resize is about three times faster.

## Limits

One host, one frame size (1242 by 375 to 224 by 224) and one thread. The Python
and C++ OpenCV methods use different versions (5.1 from PyPI, 4.6 from Ubuntu
24.04), as their users would get. Python timings include call overhead. Decoding,
inference and whole-run time are not compared. "Bit-identical" here means equal to
this project's output on this host; cross-host equality is covered separately in
[PAIRED_BENCHMARK.md](PAIRED_BENCHMARK.md).
