# Architecture

The browser simulator and native replay share an interest in inspecting sensing
behavior, but they have separate inputs, implementations and validation records.
Neither calls the other.

| Area | Implementation | Data and result |
| --- | --- | --- |
| Browser orchestration | `src/App.tsx`, `src/hooks/useSimulation.ts`, `src/components/` | Scenario editing, URL hash, playback, panels and export |
| Planning | `src/planning/`, `src/simulation/terrain.ts` | BFS step-count baseline; A*/Dijkstra terrain-weighted routes |
| Localization | `src/localization/`, `src/sensors/` | Synthetic observations, range least squares and a position/velocity Kalman filter |
| Browser export | `src/telemetry/`, `analysis/` | Versioned JSON and CSV; offline plots and planner summaries |
| Native input | `native/src/replay_manifest.cpp`, `frame_files.cpp`, `sha256.cpp` | Ordered manifest and verified bounded frame/model bytes |
| Decode and preprocessing | `native/src/png_decode.cpp`, `preprocess*.cpp` | RGB8 buffers and explicit float32 tensor contracts |
| Inference | `native/src/inference.cpp` | Pinned ONNX Runtime CPU; one input/output; per-frame JSONL |
| Execution and comparison | `native/tools/compare_configurations.py`, `compare.py` | Two explicit executions, identity/numerical differences and measured latency |
| Spatial and viewer adapters | `native/tools/kitti_adapter.py`, `rerun_adapter.py` | Authorized recording import, ENU/skew metadata and optional Rerun export |

## Native data flow

```mermaid
flowchart TD
    A["Recording and manifest"] --> B["Verified bytes and preprocessing"]
    B --> C["Pinned CPU inference"]
    C --> D["Retained per-frame results"]
    D --> E["Configuration comparison"]
    D --> F["Rerun inspection"]
    E --> F
```

Model and recording hashes identify consumed bytes. Per-frame latency excludes
process startup and serialization; whole-command wall time includes them.
Comparison separates identity changes from numerical differences and missing or
reordered frames. Spatial metadata is displayed alongside image-model outputs;
it is not fused into those predictions.

## Tests and remaining limits

Browser tests cover planning, estimation, imported scenarios and telemetry.
Native tests cover malformed manifests, file identity, bounded decoding,
preprocessing against Python references, inference and relocated installation.
The included model is a synthetic arithmetic fixture. CI does not contain private
recordings or replace human desktop acceptance.

Planning, search animation, robot runs, pause, step and replay live in the
`useSimulation` hook. `App.tsx` keeps the scenario, editor and import state and
writes the scenario, planner and dynamic mode to the URL hash.
Current output-cleanup and artifact-recovery work is tracked in the
[project status](status.md) and the
[native release checklist](../native/records/RELEASE_READINESS_2026_10.md).
