# Native replay

The C++ runner verifies a recording’s manifest, frame timestamps and file hashes. It decodes PNG images to RGB8, resizes them and converts them to float32 tensors. A [Python reference test](PREPROCESSING.md) checks the preprocessing output. Optional [ONNX Runtime CPU inference](INFERENCE.md) writes per-frame results as JSON Lines for comparison. An [8-bit version of the model](INT8_FIDELITY.md) can be made and checked frame by frame against the float one.

The [worked example](WORKED_EXAMPLE.md) shows every command and its output on the bundled recording, starting with one command from this folder: `cmake --workflow --preset first-run`. The [quickstart](USABILITY.md) walks through installation, replaying the synthetic example twice and checking the differences. See the [data guide](ACQUISITION.md) for third-party access requirements.

## Manifest contract

Tab-separated UTF-8 with the exact header:

```text
frame_id<TAB>timestamp_ns<TAB>path<TAB>sha256
```

Rules:

- frame IDs are nonempty and unique;
- timestamps are unsigned integers and strictly increasing;
- paths are relative to the manifest directory and may not traverse outside it;
- referenced paths must resolve to regular files inside the manifest directory;
- SHA-256 declarations are 64 lowercase hexadecimal characters;
- record count and per-file byte count are bounded by the caller;
- each referenced file must match its declared SHA-256 digest.

Files are hashed with bounded streaming I/O; a complete recording is not loaded into memory.
PNG decoding additionally enforces a caller-supplied pixel-count limit before allocating
the RGB output buffer. Preprocessing rejects malformed RGB buffers and caps output allocation.

## Build

```bash
cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Debug
cmake --build native/build
python3 -m pip install mcap==1.7.0 Pillow==12.3.0   # for the MCAP import test
ctest --test-dir native/build --output-on-failure
```

On Linux, development CI also enables AddressSanitizer and UndefinedBehaviorSanitizer.
Native CI enables the pinned ONNX Runtime CPU path on Linux x86_64 and macOS
arm64, including synthetic inference, preprocessing-reference and CLI workflow
checks. Each platform compares repeat runs locally; this does not establish
cross-platform numerical equivalence or human desktop usability. No protected
recording enters CI.

## Install with ONNX Runtime included

For an inference-enabled installation that can move without keeping the original
ONNX Runtime extraction folder, configure the reviewed runtime distribution with:

```bash
cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Release \
  -DASL_ONNXRUNTIME_ROOT=/absolute/path/to/onnxruntime-distribution \
  -DASL_BUNDLE_ONNXRUNTIME=ON
cmake --build native/build
cmake --install native/build --prefix /absolute/path/to/asl-install
```

Move the entire installation, including `bin`, `lib` and `share`. ONNX Runtime
libraries, version metadata and license notices are included. The executable uses
a relative runtime-library path. Linux and macOS CI test a moved installation with
the original runtime directory unavailable, using synthetic inference fixtures.

Run `asl-install/bin/asl-example /path/to/new-example-output` to check
two exact-repeat runs, detect a deliberately changed result record and execute
the two supported preprocessing configurations on the same included synthetic
frames. The output preserves the configuration run logs, per-frame comparison
and reports for inspection without rerunning inference. This extends the
existing installed example; it does not claim better perception accuracy.
The installation includes the recording, arithmetic test model and Python
comparison tools, so it works outside the checkout. Python 3 must be on PATH.

This bundles ONNX Runtime, not all operating-system dependencies: libpng, zlib and
a compatible C++/OS runtime must still be installed. It is not a universal binary,
a signed macOS application, or a desktop usability result. Viewer installation and
recordings remain separate; see [USABILITY.md](USABILITY.md). The default build
continues to use the explicitly configured external ONNX Runtime directory.

Validate manifest structure:

```bash
./native/build/asl-replay validate-manifest native/examples/manifest.tsv
```

Verify the referenced file bytes:

```bash
./native/build/asl-replay verify-files native/examples/manifest.tsv
```

Decode one PNG into RGB8:

```bash
./native/build/asl-replay decode-png path/to/frame.png
```

The PNG adapter uses libpng rather than a vendored image decoder. Python 3
(standard library only) is required for the original preprocessing parity test.
The optional model-specific parity test requires Pillow 12.3.0. Real-sequence
validation and visualization remain separate from this native core. No sensor
fusion, model accuracy, or cross-platform bitwise inference claim is made.

### Prospective graph optimization probe

The optional `--graph-optimization basic` run setting uses ONNX Runtime basic
graph rewrites; the default remains `disabled`. Every record identifies the
selected level. Unknown levels fail before output publication.

```bash
python3 native/tools/optimization_probe.py /path/to/asl-replay /path/to/manifest.tsv /path/to/model.onnx /fresh/evidence --model-sha SHA256
```

This retains a protocol before six interleaved disabled/basic runs, per-child
resources and full numerical comparisons. All other identities, top indices
and the ordered frame set must match; fixed tolerances are 1e-6 absolute and
relative, with exact repeats within each level. A useful speed observation
requires all three paired walls to decrease and a median reduction of at least
5%. This is a short same-host workload probe, not a confidence interval, accuracy
evaluation or permission to promote a default. Preserve negative results.
