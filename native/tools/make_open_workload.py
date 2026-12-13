"""Write a deterministic, openly redistributable recording at KITTI camera size.

The frames are synthetic (gradients, shapes and seeded texture that move a few
pixels per frame); they are not camera images and say nothing about perception.
They match the KITTI raw left-colour geometry (1242x375 RGB8 PNG by default) so
that preprocessing arithmetic, which depends on image size and not on content,
does the same amount of work as on the private KITTI case study. PNG decode
cost does depend on content and compression, so decode timings from this
workload do not transfer to KITTI.

Standard library only. Identical arguments produce byte-identical files.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import struct
import zlib
from pathlib import Path


def png_bytes(width, height, rows):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    raw = b"".join(b"\0" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def base_scene(width, height, seed):
    rng = random.Random(seed)
    horizon = height * 2 // 5
    rows = []
    for y in range(height):
        row = bytearray(width * 3)
        for x in range(width):
            if y < horizon:  # sky gradient
                r, g, b = 120 + y // 3, 160 + y // 4, 230 - y // 6
            else:  # road/ground gradient with lane-like stripes
                depth = (y - horizon) / (height - horizon)
                r = g = b = int(70 + 60 * depth)
                if abs(x - width // 2) < 3 + int(8 * depth) and (y // 12) % 2:
                    r, g, b = 230, 230, 210
            row[3 * x : 3 * x + 3] = bytes((r % 256, g % 256, b % 256))
        rows.append(row)
    # Blocky "objects" with seeded texture so compression is not trivial.
    for _ in range(24):
        w = rng.randrange(min(30, width // 4), min(160, width // 2))
        h = rng.randrange(min(20, height // 4), min(120, height // 2))
        x0, y0 = rng.randrange(0, width - w), rng.randrange(horizon // 2, height - h)
        colour = [rng.randrange(256) for _ in range(3)]
        for y in range(y0, y0 + h):
            texture = rng.randbytes(w * 3)
            for i in range(w * 3):
                rows[y][3 * x0 + i] = (colour[i % 3] + (texture[i] & 0x1F)) % 256
    return [bytes(r) for r in rows]


def write_workload(output, frames=108, width=1242, height=375, seed=20110926):
    if not 1 <= frames <= 1000 or not 16 <= width <= 4096 or not 16 <= height <= 4096:
        raise ValueError("frames 1..1000 and sizes 16..4096 required")
    output = Path(output)
    output.mkdir()
    base = base_scene(width, height, seed)
    rng = random.Random(seed + 1)
    lines = ["frame_id\ttimestamp_ns\tpath\tsha256"]
    for i in range(frames):
        shift = (i * 7) % width * 3  # pan a few pixels per frame
        rows = [row[shift:] + row[:shift] for row in base]
        # One fresh noisy band per frame so no two frames are identical.
        band = rng.randrange(0, height - 8)
        for y in range(band, band + 8):
            rows[y] = rng.randbytes(width * 3)
        name = f"{i:010d}.png"
        data = png_bytes(width, height, rows)
        (output / name).write_bytes(data)
        # ~10 Hz timestamps like KITTI raw, in nanoseconds.
        lines.append(
            f"{i:010d}\t{1317042000000000000 + i * 103_600_000}\t{name}\t"
            f"{hashlib.sha256(data).hexdigest()}"
        )
    manifest = output / "manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("output", type=Path, help="new directory to create")
    p.add_argument("--frames", type=int, default=108)
    p.add_argument("--width", type=int, default=1242)
    p.add_argument("--height", type=int, default=375)
    p.add_argument("--seed", type=int, default=20110926)
    a = p.parse_args()
    try:
        manifest = write_workload(a.output, a.frames, a.width, a.height, a.seed)
    except (ValueError, OSError) as error:
        p.exit(2, f"workload failed: {error}\n")
    print(f"manifest: {manifest}")
    print(f"manifest_sha256: {hashlib.sha256(manifest.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
