"""Write an asl manifest for every frame of one KITTI synced camera folder.

kitti_adapter.py also aligns poses and needs the OXTS folder; this needs only
``image_02`` (timestamps.txt and data/*.png), which is all a model replay uses.

    python3 native/tools/camera_manifest.py 2011_09_26_drive_0001_sync [--camera image_02]

Writes ``<sequence>/asl-camera-manifest.tsv`` and refuses to overwrite it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kitti_adapter import digest, snapshot, times, validate_inventory  # noqa: E402


def write(sequence: Path, camera: str = "image_02") -> Path:
    sequence = sequence.resolve()
    stamps = times(None, snapshot(sequence / camera / "timestamps.txt", 2_000_000))
    validate_inventory(sequence / camera / "data", ".png", len(stamps))
    lines = ["frame_id\ttimestamp_ns\tpath\tsha256"]
    for i, stamp in enumerate(stamps):
        relative = f"{camera}/data/{i:010}.png"
        lines.append(f"{i:010}\t{stamp}\t{relative}\t{digest(sequence / relative)}")
    out = sequence / "asl-camera-manifest.tsv"
    with out.open("x", encoding="utf-8", newline="") as stream:
        stream.write("\n".join(lines) + "\n")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("sequence", type=Path)
    p.add_argument("--camera", default="image_02")
    a = p.parse_args()
    print(write(a.sequence, a.camera))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
