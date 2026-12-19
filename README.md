# Navigation & Replay

[![CI](https://github.com/Kushrishi/navigation-replay/actions/workflows/ci.yml/badge.svg)](https://github.com/Kushrishi/navigation-replay/actions/workflows/ci.yml)
[![Native CI](https://github.com/Kushrishi/navigation-replay/actions/workflows/native-ci.yml/badge.svg)](https://github.com/Kushrishi/navigation-replay/actions/workflows/native-ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Can image preparation for a vision model run faster without changing a single output?**

A C++ and Python replay tool that runs one camera recording through two versions of image preparation and reports any change in outputs or speed, plus a browser route planner.

[Live demo](https://kushrishi.github.io/navigation-replay/) · [How far to trust this](trust/README.md) · [Write-up](https://kushrishi.com/projects/navigation-replay) · [Benchmark method](native/PAIRED_BENCHMARK.md) · [Status](docs/status.md)

![Two horizontal bars split into three stages: decode, prepare and model. The prepare stage shrinks from 8.2 to 1.6 milliseconds per frame. The other stages stay about the same.](docs/assets/overview.png)

*Median time per frame per stage, original against new code, 40 randomized run pairs on 108 KITTI frames.*

## Result

The new C++ image preparation skips pixels the model never sees. The stage took **80.1% less time** (95% interval 78.8 to 80.8), about five times as fast, and the whole run **13.0% less time** (10.2 to 15.1), with **bit-identical model outputs** in every run.

- Measured on a real 108-frame KITTI driving recording, 40 randomized pairs of runs, one cloud host (4 vCPU Xeon), MobileNetV2 on ONNX Runtime CPU with one thread.
- Decode and inference, which the change does not touch, showed no measurable change (their intervals include zero). That is a built-in check that the method is not picking up host noise.
- An open synthetic workload at the same image size lets anyone rerun it: 79.4% (79.3 to 79.7) for image preparation.
- Limits: one model, one recording. The open workload was also rerun on Apple silicon (M3 Max): 81.7% (81.6 to 81.8) less image preparation time, outputs identical, and on hosted Apple, Arm and x86-64 runners: 78.5% to 82.5% less time in all 40 pairs on each. Real KITTI frames are measured on one host only. Output equality is checked; accuracy and safety are not measured.
- Against common libraries, on the same frames and one thread ([plan fixed first](native/PREP_HEAD_TO_HEAD_PROTOCOL.md), [result](native/PREP_HEAD_TO_HEAD.md)): this is the only one of seven methods whose output matches its written contract bit for bit, and the faster of the two within its 1e-6 tolerance. OpenCV's C++ 8-bit resize is about three times faster, but it rounds differently, by up to 0.014.
- Against hyperfine and pyperf, with 10 runs of each build ([plan fixed first](native/SPEED_CLAIM_COMPARISON_PROTOCOL.md), [result](native/SPEED_CLAIM_COMPARISON.md)): the paired method made the fewest false speed claims between identical builds (1 of 40) but found small planted slowdowns least often, so it ranks second of three behind pyperf. Its earlier results used 40 pairs for much larger changes. A retest on another host read the same pairs with a signed-rank interval ([plan](native/SPEED_CLAIM_RETEST_PROTOCOL.md), [result](native/SPEED_CLAIM_RETEST.md)): it found the most slowdowns (41 of 50) but made 5 false claims in 40, above the plan's limit of 2, so the fix failed and the tool keeps its rule. pyperf and hyperfine made 8 and 9 false claims on that host.

Method, statistics and data: [native/PAIRED_BENCHMARK.md](native/PAIRED_BENCHMARK.md). The first, three-pair measurement is in the [case study](native/CONTROLLED_REPLAY_CASE_STUDY.md).

### A skin-lesion classifier on real dermoscopy images

The same check, fixed in advance and run on images the code never saw during development: 300 HAM10000 dermoscopy images and a 7-diagnosis skin-lesion classifier from [Prediction Diff's study](https://github.com/Kushrishi/prediction-diff/blob/main/docs/medical-device-update.md). Prepared images were identical for all 300, and the classifier's outputs were **bit-identical in all 80 runs**. Image preparation took **58.2% less time** (95% interval 57.8 to 58.3), less than on driving frames because these images are closer to square and less is cropped away. The whole run took 7.8% less time, though the model-stage control also moved by about 1%. Details: [native/DERMOSCOPY_REPLAY.md](native/DERMOSCOPY_REPLAY.md).

### An 8-bit model, checked frame by frame

The replay tool can also run an 8-bit version of the model, calibrated on real frames, and report how far to trust it. On eight driving recordings kept aside from calibration (1,662 frames), inference took **67% less time** (95% interval 66 to 69) and the file 3.6 times smaller. Where the float model was sure of its answer, the 8-bit model agreed on 181 of 182 frames. Over all frames it agreed on 80.7%, mostly swapping near-tied classes, and the report ranks the frames most likely to have changed so a person can check those first. Details: [native/INT8_FIDELITY.md](native/INT8_FIDELITY.md).

## Try it

### Route planner

Open the [live demo](https://kushrishi.github.io/navigation-replay/), or run it locally with Node.js:

```bash
npm ci
npm test
npm run dev
```

Then open `http://localhost:5173/navigation-replay/`. Edit the grid and watch BFS, A* and Dijkstra replan; compare a Kalman filter with a range-based estimator; export telemetry as JSON or CSV for [analysis in Python](analysis/README.md).

### Native replay tool, from source

Needs a C++17 compiler, CMake 3.25 or newer, Python 3 and libpng headers. From a clone, one command builds the tool, runs the tests and checks the [worked example](native/WORKED_EXAMPLE.md):

```bash
cd native && cmake --workflow --preset first-run
```

It ends with `100% tests passed`. CTest reports `mcap_import` as skipped unless `mcap==1.7.0` and `Pillow==12.3.0` are installed. `native/build/first-run/asl-replay --help` lists the commands and `--version` prints the version and commit.

The [worked example](native/WORKED_EXAMPLE.md) shows each step and its output: the tool accepts the bundled recording and refuses two tampered copies. With ONNX Runtime (three more commands, on the same page) it replays the recording twice, finds the runs identical and catches an edited result.

With CMake 3.20 to 3.24, run the steps by hand:

```bash
cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Debug
cmake --build native/build
ctest --test-dir native/build --output-on-failure
./native/build/asl-replay validate-manifest native/examples/manifest.tsv
```

### Native replay tool, prebuilt

Download `asl-replay-linux-x64` or `asl-replay-osx-arm64` from the latest [Native package run](https://github.com/Kushrishi/navigation-replay/actions/workflows/native-package.yml) that ran weekly or by hand (pushes build Linux only; Artifacts, GitHub sign-in needed), unpack it and run `python3 ./bin/asl-example first-run`. ONNX Runtime is bundled; Linux needs libpng and macOS needs `brew install libpng` ([details](native/BINARY_PACKAGE.md)).

Next: [build with ONNX Runtime and run the synthetic example](native/USABILITY.md), then [compare your own recording and open it in Rerun](native/INSTALLED_RECORDING_WORKFLOW.md).

![Route planner with an edited grid, the planned route and localization estimates](docs/assets/simulator-cockpit.png)

## How the replay tool works

1. A manifest lists every frame with its timestamp and SHA-256 hash; the runner refuses anything that does not match.
2. Each preprocessing version decodes, resizes and normalizes the frames and runs the same ONNX model.
3. Python tools match the two runs frame by frame: order, predictions and per-stage timing.
4. An optional adapter writes a [Rerun](https://rerun.io) file so you can step through any changed frames.

Recordings can come from KITTI or from an [MCAP log](native/MCAP_IMPORT.md) (ROS 2 or Foxglove image topics, no ROS install needed). This is not a simulator: it replays recorded frames through a model. Rerun is the viewer; this tool supplies the checked inputs, tested preprocessing and the comparison.

## Repository layout

| Folder | Contents |
| --- | --- |
| `src/` | Browser route planner (TypeScript, React, Vite) |
| `tests/browser/` | Browser end-to-end tests |
| `analysis/` | Python telemetry analysis and a numerical audit |
| `native/` | Replay tool: C++ in `src/` and `include/`, Python in `tools/`, tests in `tests/`, guides as `.md` |
| `native/records/` | Dated validation and release-readiness records |
| `docs/` | Architecture, status, figures and benchmark data |

## Known issues

- Prebuilt packages cover Linux x64 and Apple-silicon macOS only, and are tested by unpacking on a clean CI runner, not yet by an outside user. Reopening saved Rerun sessions is untested.
- One earlier run left temporary `.partial`/`.lock` files behind for an unknown reason; the tool now detects them and stops.

Details: [release checklist](native/records/RELEASE_READINESS_2026_10.md).

## How I work

I set the question for each project, fix the test plan and the held-out data in the repository before the main results are run, and decide what the results show, including when a method fails. I use AI coding assistants to help write and fix code, tests and documentation, and to suggest ideas. I decide which changes are kept, and I am responsible for every result. Reporting each measurement with its uncertainty is a habit from my training in geomatics.

## Cite and license

Cite with [CITATION.cff](CITATION.cff). Source code is under the [MIT License](LICENSE). ONNX Runtime, MobileNetV2, KITTI, libpng and Rerun are third-party components with their own terms; private recordings are not distributed here.

Questions, a bug, or used it in your own work? [Open an issue](https://github.com/Kushrishi/navigation-replay/issues/new/choose).
