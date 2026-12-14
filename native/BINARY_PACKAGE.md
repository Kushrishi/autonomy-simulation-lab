# asl-replay prebuilt package

A relocatable Release build of the native replay tool with ONNX Runtime 1.30.0 (CPU)
bundled. Unpack it anywhere; no compiler, CMake or source checkout is needed.

## Get it

Each push to `main` that touches `native/` builds `asl-replay-linux-x64.tar.gz` and
`asl-replay-osx-arm64.tar.gz` in the
[Native package workflow](https://github.com/Kushrishi/autonomy-simulation-lab/actions/workflows/native-package.yml).
Open the latest successful run and download the package for your system from
**Artifacts** (GitHub asks you to sign in). Each package has a `.sha256` file;
the source commit is in `share/asl-replay/SOURCE_COMMIT`.

## Requirements

- **Linux x64:** glibc from Ubuntu 24.04 or newer, `libpng16` (installed on most
  desktops; `sudo apt-get install libpng16-16t64` otherwise) and Python 3.
- **macOS on Apple silicon:** `brew install libpng` and Python 3.

## First run

```bash
shasum -a 256 -c asl-replay-linux-x64.tar.gz.sha256
tar -xzf asl-replay-linux-x64.tar.gz
cd asl-replay-linux-x64
./bin/asl-replay --help
python3 ./bin/asl-example ~/asl-first-run
```

`asl-example` replays a small synthetic recording twice, checks the two runs match
exactly, checks that a deliberately edited result is caught, and runs two
preprocessing configurations. It prints a JSON summary and writes reports into the
folder you name. Next, follow `share/asl-replay/INSTALLED_RECORDING_WORKFLOW.md` to
compare your own recording.

CI unpacks each package on a fresh runner with no build tools and runs this
example before keeping it. That is the extent of the testing: other Linux
distributions, Intel Macs and Windows are not covered.
