"""Turn HAM10000 dermoscopy JPEGs into a replay recording (PNG frames + manifest).

    python3 native/tools/dermoscopy_frames.py IMAGES IDS OUTPUT [--count 300]

IMAGES is a folder holding the ``ISIC_*.jpg`` files (searched recursively). IDS
is a text file or a Prediction Diff ``policy.json``; the image IDs it lists are
sorted and the first COUNT are used, as fixed in DERMOSCOPY_REPLAY_PROTOCOL.md.
Each JPEG is decoded once with Pillow and saved as an 8-bit RGB PNG holding
exactly the decoded pixels. Writes OUTPUT/frames/*.png and OUTPUT/manifest.tsv
(frame_id, timestamp_ns, path, sha256) and refuses an existing OUTPUT.

HAM10000 is CC BY-NC 4.0; do not commit the frames.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image


def image_ids(source: Path) -> list[str]:
    text = source.read_text(encoding="utf-8")
    if source.suffix == ".json":
        return sorted(case["case_id"] for case in json.loads(text)["cases"])
    return sorted(line.strip() for line in text.splitlines() if line.strip())


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("images", type=Path)
    p.add_argument("ids", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--count", type=int, default=300)
    a = p.parse_args()
    found = {path.stem: path for path in sorted(a.images.rglob("ISIC_*.jpg"))}
    chosen = image_ids(a.ids)[: a.count]
    missing = [i for i in chosen if i not in found]
    if missing:
        raise SystemExit(f"{len(missing)} images missing, e.g. {missing[:3]}")
    (a.output / "frames").mkdir(parents=True)
    lines = ["frame_id\ttimestamp_ns\tpath\tsha256"]
    for index, image_id in enumerate(chosen):
        relative = f"frames/{image_id}.png"
        with Image.open(found[image_id]) as image:
            image.convert("RGB").save(a.output / relative, format="PNG")
        digest = hashlib.sha256((a.output / relative).read_bytes()).hexdigest()
        lines.append(f"{image_id}\t{1_000_000_000 + index * 100_000_000}\t{relative}\t{digest}")
    manifest = a.output / "manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(manifest, hashlib.sha256(manifest.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
