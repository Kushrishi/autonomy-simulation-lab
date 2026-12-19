"""WORKED_EXAMPLE.md must show what the commands really print.

Usage: test_worked_example.py ASL_REPLAY [--inference]

The ```bash blocks on the page run in order in one bash shell from native/,
with the binary named on the page replaced by ASL_REPLAY. The output of each
block (stdout and stderr) must equal the ```text block that follows it, or be
empty when no text block follows. The value of $OUT is shown as "$OUT"; the
p50/p95 latency numbers, the result-file hashes (the files hold the latency)
and ONNX Runtime's own warning lines about the host are ignored. ```sh blocks (install steps) are not run.
Blocks after the "## Part 2" heading need ONNX Runtime and run only with
--inference.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1]
PAGE = NATIVE / "WORKED_EXAMPLE.md"
FENCE = re.compile(r"^```(\w*)\n(.*?)^```$", re.DOTALL | re.MULTILINE)
BINARY = re.compile(r"build/(?:first-run|inference)/asl-replay")
LATENCY = re.compile(r'("p(?:50|95)": )[-+0-9.eE]+')
# Result files hold the measured latency, so their SHA-256 changes from run to run.
RESULT_HASH = re.compile(r'("(?:baseline|candidate)": )"[0-9a-f]{64}"')
# ONNX Runtime warns about the host (for example PCI device discovery on cloud VMs).
ORT_WARNING = re.compile(r"^.*\[W:onnxruntime:.*\n", re.MULTILINE)
MARKER = "@@worked-example-step@@"


def steps(text: str, inference: bool) -> list[tuple[str, str]]:
    part2 = text.index("\n## Part 2")
    blocks = [(m.start(), m.group(1), m.group(2)) for m in FENCE.finditer(text)]
    found = []
    for i, (start, lang, body) in enumerate(blocks):
        if lang != "bash" or (start > part2 and not inference):
            continue
        following = blocks[i + 1] if i + 1 < len(blocks) else None
        expected = following[2] if following and following[1] == "text" else ""
        found.append((body, expected))
    return found


def normalise(output: str, out_dir: str) -> str:
    output = ORT_WARNING.sub("", output)
    output = LATENCY.sub(r"\1#", output.replace(out_dir, "$OUT"))
    return RESULT_HASH.sub(r"\1#", output)


def main() -> int:
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--inference"]):
        print(__doc__, file=sys.stderr)
        return 2
    binary = shlex.quote(str(Path(sys.argv[1]).resolve()))
    inference = sys.argv[2:] == ["--inference"]
    bash = shutil.which("bash")
    if bash is None:
        print("bash not found", file=sys.stderr)
        return 2
    pairs = steps(PAGE.read_text(encoding="utf-8"), inference)
    if len(pairs) < 7:
        print(f"expected at least 7 runnable steps, found {len(pairs)}", file=sys.stderr)
        return 1

    script = ["set -u"]
    for body, _ in pairs:
        body = BINARY.sub(binary, body)
        body = re.sub(r"^python3 ", shlex.quote(sys.executable) + " ", body, flags=re.M)
        script += [f"echo {MARKER}", body.rstrip("\n")]
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, TMPDIR=tmp)
        run = subprocess.run(
            [bash, "-c", "\n".join(script)],
            cwd=NATIVE,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=300,
        )
        outputs = run.stdout.split(MARKER + "\n")[1:]
        match = re.search(re.escape(tmp) + r"/tmp\.[A-Za-z0-9]+", run.stdout)
        out_dir = match.group(0) if match else tmp
        failures = 0
        if run.returncode != 0 or len(outputs) != len(pairs):
            print(f"walkthrough stopped early (exit {run.returncode}):\n{run.stdout}")
            return 1
        for step, ((body, expected), actual) in enumerate(zip(pairs, outputs), 1):
            actual = normalise(actual, out_dir)
            if actual != normalise(expected, out_dir):
                failures += 1
                print(f"step {step} differs from WORKED_EXAMPLE.md\n$ {body}")
                print(f"--- page\n{expected}--- actual\n{actual}---")
    part = "parts 1 and 2" if inference else "part 1"
    if failures:
        print(f"worked example: {failures} of {len(pairs)} steps differ ({part})")
        return 1
    print(f"worked example: all {len(pairs)} steps match WORKED_EXAMPLE.md ({part})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
