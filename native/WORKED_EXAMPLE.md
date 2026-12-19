# Worked example

This page walks through one check on the synthetic recording bundled in
[examples/synthetic](examples/synthetic): first that the replay tool accepts the
recording and refuses two tampered copies of it, then (with ONNX Runtime) that two
replays of it match exactly and that a changed result is caught. Every command
and its output below are copied from a real run. The `worked_example` test in
CTest runs the same commands and fails if the output differs from this page,
apart from latency numbers, the hashes of result files (which contain the
latency) and warnings that ONNX Runtime prints about some hosts.

## What the example is and what it should show

This design was written down before the example was first run.

- Input: the bundled recording, two frames (`f0`, `f1`, timestamps 1 and 2 ns)
  that both point to one 3 by 2 PNG of constant colour. It is project-generated,
  not a sensor recording ([provenance](examples/synthetic/PROVENANCE.md)).
- Part 1 needs no ONNX Runtime. The manifest is valid, both frame files match
  their SHA-256, and the PNG decodes to 3 by 2 pixels (18 RGB bytes). Two
  tampered copies are then made with `tools/faults.py`: one with a wrong hash in
  the manifest for `f0`, one with a changed byte in the copied frame file.
  `verify-files` must refuse both with exit status 1, and the original
  recording must still pass afterwards.
- Part 2 needs ONNX Runtime. The recording is replayed twice through the
  bundled channel-mean model (an arithmetic fixture, not a perception model).
  The two runs must match exactly with zero tolerance (exit status 0). A copy of
  the first run's results with the first output of `f0` raised by 0.25 must be
  reported as a change in `f0` only (exit status 1).
- Not shown: accuracy (the frames have no labels), speed (latency is measured but
  meaningless on two tiny frames) and anything about real recordings.

## Part 1: one command, no ONNX Runtime

Needs a C++17 compiler, CMake 3.25 or newer, Python 3 and libpng headers. From
a clone of the repository:

```sh
cd native
cmake --workflow --preset first-run
```

This configures a Release build in `build/first-run`, builds it, and runs the
tests, including the `worked_example` test that runs Part 1 of this page. With
CMake 3.28 it ends as below; newer versions word the summary line slightly
differently (`100% tests passed out of 16`).

```text
100% tests passed, 0 tests failed out of 16

Total Test time (real) =   2.06 sec

The following tests did not run:
	  8 - mcap_import (Skipped)
```

The MCAP import test is skipped unless `mcap` and Pillow are installed
(`python3 -m pip install mcap==1.7.0 Pillow==12.3.0`).

The steps below run from `native/`. `$OUT` is a new temporary folder; the
outputs below show it as `$OUT`, your terminal shows the real path.

```bash
OUT="$(mktemp -d)"
```

Check that the manifest is well formed:

```bash
build/first-run/asl-replay validate-manifest examples/synthetic/manifest.tsv
```

```text
manifest valid
frames: 2
first_timestamp_ns: 1
last_timestamp_ns: 2
```

Check that every frame file exists and matches the hash in the manifest:

```bash
build/first-run/asl-replay verify-files examples/synthetic/manifest.tsv
```

```text
frame files valid
frames: 2
total_bytes: 146
```

Decode the frame:

```bash
build/first-run/asl-replay decode-png examples/synthetic/frame.png
```

```text
PNG valid
width: 3
height: 2
rgb_bytes: 18
```

Make a copy of the recording whose manifest declares a wrong hash for `f0`, and
check it. `faults.py` prints the path of the copied manifest, and
`echo "exit $?"` prints the exit status:

```bash
python3 tools/faults.py manifest examples/synthetic/manifest.tsv "$OUT/wrong-hash" --kind wrong-hash
build/first-run/asl-replay verify-files "$OUT/wrong-hash/manifest.tsv"; echo "exit $?"
```

```text
$OUT/wrong-hash/manifest.tsv
verify-files failed: SHA-256 mismatch for frame f0: frame.png
exit 1
```

Make a copy whose frame file has one changed byte, and check it:

```bash
python3 tools/faults.py manifest examples/synthetic/manifest.tsv "$OUT/corrupt" --kind corrupt
build/first-run/asl-replay verify-files "$OUT/corrupt/manifest.tsv"; echo "exit $?"
```

```text
$OUT/corrupt/manifest.tsv
verify-files failed: SHA-256 mismatch for frame f0: frame.png
exit 1
```

The original recording is untouched:

```bash
build/first-run/asl-replay verify-files examples/synthetic/manifest.tsv; echo "exit $?"
```

```text
frame files valid
frames: 2
total_bytes: 146
exit 0
```

Each tampered copy has a `fault.json` that records the hash of the original
manifest and what was changed.

## Part 2: replay and compare, with ONNX Runtime

Download and unpack the pinned ONNX Runtime 1.30.0 CPU package (the script checks
its SHA-256), then build and test with it. On Apple silicon use `osx-arm64` and on
64-bit Arm Linux `linux-arm64` in place of `linux-x64`:

```sh
curl --fail --location --retry 3 -o build/onnxruntime.nupkg https://api.nuget.org/v3-flatcontainer/microsoft.ml.onnxruntime/1.30.0/microsoft.ml.onnxruntime.1.30.0.nupkg
python3 tools/prepare_onnxruntime.py build/onnxruntime.nupkg linux-x64 build/onnxruntime
cmake --workflow --preset inference
```

The `inference` preset builds in `build/inference` and runs every test,
including both parts of this walkthrough. The model-preprocessing test needs
Pillow 12.3.0 (`python3 -m pip install Pillow==12.3.0`); it fails with Pillow
13.0.0.

Replay the recording twice, compare the runs, and check that an edited result
is caught:

```bash
python3 tools/example.py build/inference/asl-replay "$OUT/example"
```

```text
{"exact_repeat_passed": true, "fault_frames": ["f0"], "report": "$OUT/example/report.json"}
```

Compare the two replays with zero tolerance. Latency is reported but never
counts as a difference:

```bash
python3 tools/compare.py "$OUT/example/baseline.jsonl" "$OUT/example/candidate.jsonl" --atol 0 --rtol 0; echo "exit $?"
```

```text
{
  "result_identities": {
    "baseline": "dc5e3dfbbd55d971dfe9e84c80e220cd3fb00d8fcc0bb5155a4f263dcc10e218",
    "candidate": "e072c8cce5a385cfb42973f2c5d30da8095e3fb2d9985159ad119eab775b6eae"
  },
  "tolerance": {
    "atol": 0.0,
    "rtol": 0.0
  },
  "missing": [],
  "extra": [],
  "reordered": false,
  "frames": [
    {
      "frame_id": "f0",
      "identity_differences": [],
      "top_indices_changed": false,
      "max_abs_error": 0.0,
      "mean_abs_error": 0.0,
      "numerical_changed": false
    },
    {
      "frame_id": "f1",
      "identity_differences": [],
      "top_indices_changed": false,
      "max_abs_error": 0.0,
      "mean_abs_error": 0.0,
      "numerical_changed": false
    }
  ],
  "changed_frames": [],
  "latency_ms": {
    "baseline": {
      "decode": {
        "p50": 0.022394499999999998,
        "p95": 0.03483655
      },
      "preprocess": {
        "p50": 1.347935,
        "p95": 1.4606933
      },
      "inference": {
        "p50": 0.067799,
        "p95": 0.0919757
      },
      "total": {
        "p50": 1.4562195,
        "p95": 1.60912995
      }
    },
    "candidate": {
      "decode": {
        "p50": 0.023475999999999997,
        "p95": 0.03579159999999999
      },
      "preprocess": {
        "p50": 1.2422935,
        "p95": 1.2983531499999998
      },
      "inference": {
        "p50": 0.0618635,
        "p95": 0.08973065000000001
      },
      "total": {
        "p50": 1.3471145,
        "p95": 1.44499535
      }
    }
  }
}
exit 0
```

Compare the first replay with the edited copy of its results:

```bash
python3 tools/compare.py "$OUT/example/baseline.jsonl" "$OUT/example/fault/results.jsonl" --atol 0 --rtol 0; echo "exit $?"
```

```text
{
  "result_identities": {
    "baseline": "dc5e3dfbbd55d971dfe9e84c80e220cd3fb00d8fcc0bb5155a4f263dcc10e218",
    "candidate": "e89a33ea08caab3b397cf02abc658411e22036640fff3ba0e71476adde10850c"
  },
  "tolerance": {
    "atol": 0.0,
    "rtol": 0.0
  },
  "missing": [],
  "extra": [],
  "reordered": false,
  "frames": [
    {
      "frame_id": "f0",
      "identity_differences": [],
      "top_indices_changed": false,
      "max_abs_error": 0.25,
      "mean_abs_error": 0.08333333333333333,
      "numerical_changed": true
    },
    {
      "frame_id": "f1",
      "identity_differences": [],
      "top_indices_changed": false,
      "max_abs_error": 0.0,
      "mean_abs_error": 0.0,
      "numerical_changed": false
    }
  ],
  "changed_frames": [
    "f0"
  ],
  "latency_ms": {
    "baseline": {
      "decode": {
        "p50": 0.022394499999999998,
        "p95": 0.03483655
      },
      "preprocess": {
        "p50": 1.347935,
        "p95": 1.4606933
      },
      "inference": {
        "p50": 0.067799,
        "p95": 0.0919757
      },
      "total": {
        "p50": 1.4562195,
        "p95": 1.60912995
      }
    },
    "candidate": {
      "decode": {
        "p50": 0.022394499999999998,
        "p95": 0.03483655
      },
      "preprocess": {
        "p50": 1.347935,
        "p95": 1.4606933
      },
      "inference": {
        "p50": 0.067799,
        "p95": 0.0919757
      },
      "total": {
        "p50": 1.4562195,
        "p95": 1.60912995
      }
    }
  }
}
exit 1
```

`$OUT/example/report.json` keeps both comparisons, and
`$OUT/example/configurations/report.json` compares two preprocessing
configurations run on the same frames.

Next: [compare your own recording](INSTALLED_RECORDING_WORKFLOW.md), or see
[USABILITY.md](USABILITY.md) for installing the tool and the fault fixtures.
