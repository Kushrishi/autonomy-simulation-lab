"""Check image preparation tensors frame by frame: two builds and Pillow.

    python3 native/tools/tensor_parity.py BASELINE_PROBE CANDIDATE_PROBE MANIFEST OUTPUT.json

Each probe is an ``asl_preprocess_probe`` binary (``tests/preprocess_probe.cpp``)
built from one tree. For every frame in MANIFEST it runs the ``center``
preparation in both builds and requires the printed tensors to be identical,
then requires the candidate to stay within 1e-6 of the Pillow 12.3.0 reference
(the same arithmetic as tests/preprocess_center_reference.py). Writes a JSON
summary and exits 1 if any frame fails. Needs Pillow 12.3.0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import PIL
from PIL import Image

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def reference(image: Image.Image) -> list[float]:
    w, h = image.size
    ratio = 256 / min(w, h)
    rw, rh = round(w * ratio), round(h * ratio)
    resized = image.resize((rw, rh), Image.Resampling.BILINEAR)
    left, top = rw // 2 - 112, rh // 2 - 112
    cropped = resized.crop((left, top, left + 224, top + 224)).tobytes()
    out = []
    for c in range(3):
        for value in cropped[c::3]:
            exact = (value / 255 - MEAN[c]) / STD[c]
            out.append(struct.unpack("f", struct.pack("f", exact))[0])
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("baseline_probe", "candidate_probe", "manifest", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    if PIL.__version__ != "12.3.0":
        raise SystemExit(f"Pillow 12.3.0 required, found {PIL.__version__}")
    rows = a.manifest.read_text(encoding="utf-8").splitlines()[1:]
    frames, worst, failures = 0, 0.0, []
    for row in rows:
        frame_id, _, relative, digest = row.split("\t")
        path = a.manifest.parent / relative
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{path}: hash does not match the manifest")
        with Image.open(path) as opened:
            image = opened.convert("RGB")
        w, h = image.size
        request = " ".join(map(str, [w, h, 224, 224, *image.tobytes()])).encode()
        outputs = [
            subprocess.run([str(probe), "center"], input=request, capture_output=True, check=True)
            .stdout
            for probe in (a.baseline_probe, a.candidate_probe)
        ]
        candidate = list(map(float, outputs[1].split()))
        expected = reference(image)
        error = max(abs(x - y) for x, y in zip(candidate, expected, strict=True))
        worst = max(worst, error)
        frames += 1
        if outputs[0] != outputs[1] or error > 1e-6:
            failures.append({"frame": frame_id, "builds_identical": outputs[0] == outputs[1],
                             "max_abs_error_vs_pillow": error})
    summary = {
        "manifest_sha256": hashlib.sha256(a.manifest.read_bytes()).hexdigest(),
        "frames": frames,
        "builds_identical_frames": frames - sum(not f["builds_identical"] for f in failures),
        "max_abs_error_vs_pillow": worst,
        "pillow": PIL.__version__,
        "failures": failures,
    }
    a.output.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "failures"}))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
