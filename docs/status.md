# Project status

Both tools are in maintenance. The browser route planner is complete at v1.0.2. The native replay tool works from source and has a measured, reproducible result, but no packaged release.

## Completed

| Work | Evidence | Scope |
| --- | --- | --- |
| Browser route planner v1.0.2 | Planning, localization, tests and telemetry export | Educational; not a GNSS receiver or a vehicle autonomy system |
| Native recording comparison | [Installed validation](../native/records/INSTALLED_RECORDING_VALIDATION_2026_10_10.md) on all 108 KITTI frames and both preprocessing versions | Engineering evidence on one workload, not perception accuracy |
| Crop-aware preprocessing | [Case study](../native/CONTROLLED_REPLAY_CASE_STUDY.md): three matched pairs, identical outputs, 57.5% less preprocessing time | One host, model and workload |
| Paired benchmark with exact intervals | [Method and results](../native/PAIRED_BENCHMARK.md): 40 randomized pairs on real KITTI frames, 80.1% (78.8 to 80.8) less preprocessing time and 13.0% (10.2 to 15.1) less time overall after two bit-exact changes | Real frames on one cloud host; open workload also on Apple silicon (81.7% faster preprocessing) |
| MCAP import | [Guide](../native/MCAP_IMPORT.md): ROS 2 and Foxglove image topics to a replay manifest | ROS 1 bags and rosbag2 SQLite not read |

## Open

The [release checklist](../native/records/RELEASE_READINESS_2026_10.md) lists what a native release still needs:

- a fresh-machine install by a new user and a supported dependency matrix;
- a test of reopening saved Rerun sessions;
- the cause of the earlier leftover `.partial`/`.lock` files, which the tool now detects but which is still unexplained.

The browser's [numerical audit](../analysis/numerical-audit/README.md) and its accessibility notes still apply.

## Maintenance policy

Fix demonstrated defects and compatibility problems. Expand the tool or the measured workload only for a named user need or new evaluation evidence, with acceptance criteria set first. Keep benchmark claims tied to the measured configuration, and keep input changes, output differences and timing results separate. Rerun, ONNX Runtime and the model are third-party components; do not describe their capabilities as this project's.

## Records and data

Original measurements and failed attempts are kept. The detailed [October 11 status](https://github.com/Kushrishi/navigation-replay/blob/61539437fc3723758e24782a851a7bd8748d8907/ROADMAP.md) is in repository history. Raw KITTI data, private recordings and model downloads stay outside this repository; the MIT licence does not replace dataset or model terms.
