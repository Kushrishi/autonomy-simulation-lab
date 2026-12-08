# Navigation & Replay

I built two tools for different navigation questions. In the browser, you can change a map and watch a planner find a new route. The native C++/Python runner replays the same recording through two configurations so you can see which frames, outputs and timings changed.

[Browser demo](https://kushrishi.github.io/autonomy-simulation-lab/) · [Native quickstart](native/USABILITY.md) · [Measured replay comparison](https://kushrishi.com/projects/autonomy-simulation-lab) · [Architecture](docs/architecture.md)

## Browser simulator

Compare BFS, A* and Dijkstra, add obstacles and inspect replanning. The localization examples include range-based position estimation and a Kalman filter. Export JSON or CSV telemetry for analysis in Python.

![Planning and localization simulator](docs/assets/simulator-cockpit.png)

From a checkout:

```bash
npm ci
npm test
npm run build
npm run dev
```

Open `http://localhost:5173/autonomy-simulation-lab/`. On Windows PowerShell, use `npm.cmd` if script-execution policy blocks `npm`.

In this educational simulator, BFS counts steps while A* and Dijkstra account for terrain costs. The Kalman filter consumes position observations. The separate range-based estimator consumes beacon ranges. The simplified noise model does not provide calibrated uncertainty.

Select an editor tool, then use Tab to enter the grid, arrow keys to move and Enter or Space to edit. Home/End move to the row edges; Ctrl+Home/End move to the first/last cell. Tab leaves the grid. Editing is paused during animation. These controls are in the current demo and main branch; the [v1.0.2 tag](https://github.com/Kushrishi/autonomy-simulation-lab/releases/tag/v1.0.2) predates them.

[Telemetry analysis](analysis/README.md) · [Numerical checks and corrections](analysis/numerical-audit/README.md)

## Native replay

The native runner checks recording files and timestamps, preprocesses images and runs a fixed ONNX Runtime CPU model. Python tools compare frame order, predictions and timing. Optional Rerun export adds imagery and spatial context.

I changed the C++ image preprocessing to skip pixels outside the final center crop. In three paired runs of the same 108-frame workload, median whole-process time fell by **8.97%**, with identical recorded model outputs. The separately measured preprocessing stage fell by **57.52%**.

![Three paired whole-process timing comparisons](docs/assets/publication/native-asl-wall-time-publication.png)

These measurements used one Linux host and MobileNetV2. Startup was included; cache and scheduling were not fully controlled. They describe this workload, not a general speedup.

[Measurements and method](native/CONTROLLED_REPLAY_CASE_STUDY.md) · [Figure source](docs/assets/publication/README.md)

Start with the [included synthetic example](native/USABILITY.md), then follow the [recording walkthrough](native/INSTALLED_RECORDING_WORKFLOW.md). The model, viewer and system dependencies are installed separately.

### Known issues

Build the native tool from source. One earlier run left temporary files and locks behind. The cause is still unknown. Saved JSON reports have been reopened and checked. Installation by a new user and reopening saved graphical sessions in Rerun remain untested. See the [installation guide](native/USABILITY.md) and [release checklist](native/RELEASE_READINESS_2026_10.md).

The replay compares recorded inference outputs. These tests do not measure vehicle safety or real-world driving performance.

## Documentation and credits

[Build options](native/README.md) · [Inference](native/INFERENCE.md) · [Data acquisition](native/ACQUISITION.md) · [Project status](ROADMAP.md) · [Contributing](CONTRIBUTING.md)

Both tools are in maintenance. The repository, installed commands and existing releases retain the Autonomy Simulation Lab name. The native tool supplies preprocessing, validation and comparison code. ONNX Runtime, MobileNetV2, KITTI, libpng and Rerun are third-party components.

Source code is [MIT licensed](LICENSE). Dataset and model terms remain separate; private recordings are not distributed here.
