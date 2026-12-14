# Navigation & Replay

This repository holds two independent tools; neither calls the other.

| | What it is | Who it is for |
| --- | --- | --- |
| **[Route planner demo](https://kushrishi.github.io/autonomy-simulation-lab/)** | A browser grid where you edit a map and watch BFS, A* and Dijkstra replan, with simple localization examples | Anyone learning path planning; runs in the browser, nothing to install |
| **Native replay tool** (`asl-replay`) | A C++/Python tool that runs the same camera recording through two preprocessing configurations and reports which frames, model outputs and timings changed, with optional [Rerun](https://rerun.io) export | Engineers checking whether a preprocessing change altered model outputs or speed |

[Architecture](docs/architecture.md) · [Project status](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Project write-up](https://kushrishi.com/projects/autonomy-simulation-lab)

## Measured result

Making the C++ preprocessing skip pixels that the final center crop throws away
cut the **preprocessing stage by about 57.5%** (median 57.52%; 56.6% to 58.8%
across three paired runs). **Whole-process time fell by a median of 8.97%**
(8.34% to 13.24%), because inference and startup are unchanged. Model outputs
were identical in every pair.

This is three paired runs of one 108-frame KITTI recording on one Linux x86_64
host (MobileNetV2, ONNX Runtime 1.30.0 CPU, one thread, graph optimization
off). Startup was included and cache and scheduling were not controlled. It
describes this workload, not a general speedup, and is not a confidence interval.

Source: [native/CONTROLLED_REPLAY_CASE_STUDY.md](native/CONTROLLED_REPLAY_CASE_STUDY.md)
(both results and the per-run counters) and
[docs/assets/performance_data.json](docs/assets/performance_data.json)
(whole-process pairs). [Figure source](docs/assets/publication/README.md).

![Three paired whole-process timing comparisons](docs/assets/publication/native-asl-wall-time-publication.png)

**Open rerun with confidence intervals.** On a second host (cloud Xeon, 4 vCPU),
with an openly reproducible 108-frame synthetic workload at KITTI camera size,
40 randomized paired runs gave a **55.8% preprocessing reduction (exact 95% CI
55.4% to 56.0%)** and a **12.0% whole-process reduction (10.8% to 13.4%)**, with
bit-identical model outputs in all 80 runs. Decode and inference, which the
change does not touch, showed no reduction distinguishable from zero.
A follow-up change that filters only the rows the crop reads and replaces an
identity resample with exact table normalization brought preprocessing to
**79.4% below the original (79.3% to 79.7%)** and whole-process time to **15.1%
below (14.5% to 16.6%)**, still bit-identical.
On the original real KITTI recording (same 108 frames, same cloud host),
the current code is **80.1% faster in preprocessing (78.8% to 80.8%)** and
**13.0% faster overall (10.3% to 15.1%)** than the pre-optimization code, and
the PR #39 rerun (56.7%, 8.5%) brackets the original three-pair medians.
Method, limits and data: [native/PAIRED_BENCHMARK.md](native/PAIRED_BENCHMARK.md).

## 1. Route planner demo (browser)

Open the [live demo](https://kushrishi.github.io/autonomy-simulation-lab/), or run it locally:

```bash
npm ci
npm test
npm run dev
```

Then open `http://localhost:5173/autonomy-simulation-lab/`. On Windows PowerShell,
use `npm.cmd` if script-execution policy blocks `npm`.

![Planning and localization simulator](docs/assets/simulator-cockpit.png)

- **Planning:** BFS counts steps; A* and Dijkstra account for terrain costs. Add
  obstacles and watch the route replan.
- **Localization:** a Kalman filter on position observations and a separate
  range-based estimator on beacon ranges. The noise model is simplified and does
  not give calibrated uncertainty.
- **Export:** JSON or CSV telemetry for [analysis in Python](analysis/README.md).
  See also the [numerical checks and corrections](analysis/numerical-audit/README.md).
- **Keyboard:** select an editor tool, Tab into the grid, arrow keys to move,
  Enter or Space to edit. Home/End go to row edges; Ctrl+Home/End go to the
  first/last cell. Tab leaves the grid. Editing pauses during animation. These
  controls are newer than the [v1.0.2 tag](https://github.com/Kushrishi/autonomy-simulation-lab/releases/tag/v1.0.2).

## 2. Native replay tool (C++/Python, optional Rerun)

The runner checks a recording's manifest, timestamps and file hashes, decodes and
preprocesses PNG frames, and runs a fixed ONNX Runtime CPU model. Python tools
then compare the two runs frame by frame: order, predictions and timing. An
optional adapter writes a Rerun `.rrd` file with camera images, top predictions,
latency, changed-frame flags and, if available, the ENU position track, so you can
step through the changed frames.

Quickstart (source build; needs a C++17 compiler, CMake 3.20+, Python 3 and libpng headers):

```bash
cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Debug
cmake --build native/build
ctest --test-dir native/build --output-on-failure
./native/build/asl-replay validate-manifest native/examples/manifest.tsv
```

Next steps:

1. [Build with ONNX Runtime and run the included synthetic example](native/USABILITY.md)
   (`asl-example` runs both configurations and shows a detected difference).
2. [Compare your own recording and open it in Rerun](native/INSTALLED_RECORDING_WORKFLOW.md).
3. Reference: [build options](native/README.md), [inference](native/INFERENCE.md),
   [preprocessing](native/PREPROCESSING.md), [KITTI import and Rerun export](native/SPATIAL_ADAPTERS.md),
   [getting the data](native/ACQUISITION.md).

## How it compares

- **[Rerun](https://rerun.io)** is the viewer, not a competitor. This tool produces
  the two runs and the frame-by-frame diff, then hands the result to Rerun as an
  `.rrd` file. A capable script plus Rerun can do the same comparison; what this
  repo adds is checked input contracts, tested C++ preprocessing and the measured
  optimization above.
- **[Foxglove](https://foxglove.dev) and ROS 2 bag tooling (rosbag2, MCAP)** are
  for recording, playing back and visualizing robot logs. The [MCAP importer](native/MCAP_IMPORT.md)
  turns a camera topic from an MCAP log (ROS 2 `sensor_msgs` Image or
  CompressedImage, or Foxglove CompressedImage or RawImage) into a replay
  manifest. It needs no ROS install. ROS 1 bags and rosbag2 SQLite files are
  not read; convert them to MCAP first. The KITTI importer is unchanged.
- **Not a simulator.** It replays recorded frames through a model; it does not
  simulate sensors or vehicles, and the browser demo is an educational planner.

## Known issues

- Build from source only; the model, Rerun and system libraries are installed
  separately. There is no packaged native release.
- One earlier run left temporary `.partial`/`.lock` files behind. The cause is
  still unknown; the tool now detects and stops on such leftovers.
- Installation by a new user and reopening saved Rerun sessions are untested.
- The replay compares recorded model outputs. It does not measure accuracy,
  vehicle safety or real-world driving performance.

See the [release checklist](native/RELEASE_READINESS_2026_10.md) for details.

## Credits and license

Both tools are in maintenance. The repository and installed commands keep the
Autonomy Simulation Lab (ASL) name. ONNX Runtime, MobileNetV2, KITTI, libpng and
Rerun are third-party components; this repo supplies the input checks,
preprocessing and comparison code.

Source code is [MIT licensed](LICENSE). Dataset and model terms are separate;
private recordings are not distributed here.
