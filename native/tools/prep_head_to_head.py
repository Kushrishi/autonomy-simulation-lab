"""Image preparation head-to-head: asl-rgb-bilinear-v1 against OpenCV and torchvision.

Carries out native/PREP_HEAD_TO_HEAD_PROTOCOL.md:

    python native/tools/prep_head_to_head.py ZIP TIMING_BINARY OUT RESULT --opencv OPENCV_BINARY

ZIP is KITTI raw 2011_09_26_drive_0001_sync.zip; TIMING_BINARY is
asl_prep_timing from a Release build; OPENCV_BINARY (--opencv) is
tools/prep_timing_opencv.cpp built as its header says. Needs NumPy, Pillow, opencv-python-headless,
torch and torchvision. KITTI is CC BY-NC-SA 3.0: frames and tensors stay in OUT;
RESULT holds only timings and differences.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import random
import subprocess
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import torch
import torchvision
from PIL import Image
from torchvision.transforms import v2

ZIP_SHA256_PREFIX = "7827a821"
SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
SEED = 20261216
ROUNDS = 5
REPEATS = 10
WARMUP = 3
BOOTSTRAP_DRAWS = 2000
TOLERANCE = 1e-6


def frames(archive: Path) -> list[np.ndarray]:
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if not digest.startswith(ZIP_SHA256_PREFIX):
        raise SystemExit(f"{archive}: unexpected SHA-256 {digest}")
    with zipfile.ZipFile(archive) as handle:
        names = sorted(
            n for n in handle.namelist() if "/image_02/data/" in n and n.endswith(".png")
        )
        return [np.asarray(Image.open(io.BytesIO(handle.read(n))).convert("RGB")) for n in names]


def contract(image: np.ndarray) -> np.ndarray:
    """asl-rgb-bilinear-v1 in float64, vectorized from native/tests/preprocess_reference.py."""
    h, w, _ = image.shape
    pixels = image.astype(np.float64)
    py = np.clip((np.arange(SIZE) + 0.5) * h / SIZE - 0.5, 0, h - 1)
    px = np.clip((np.arange(SIZE) + 0.5) * w / SIZE - 0.5, 0, w - 1)
    y0, x0 = np.floor(py).astype(int), np.floor(px).astype(int)
    dy, dx = (py - y0)[:, None, None], (px - x0)[None, :, None]
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    top = pixels[y0][:, x0] * (1 - dx) + pixels[y0][:, x1] * dx
    bottom = pixels[y1][:, x0] * (1 - dx) + pixels[y1][:, x1] * dx
    value = (top * (1 - dy) + bottom * dy) / 255
    value = (value - np.array([0.485, 0.456, 0.406])) / np.array([0.229, 0.224, 0.225])
    return value.astype(np.float32).transpose(2, 0, 1)


def opencv_u8(image: np.ndarray) -> np.ndarray:
    resized = cv2.resize(image, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    return np.ascontiguousarray(((resized.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1))


def opencv_f32(image: np.ndarray) -> np.ndarray:
    resized = cv2.resize(image.astype(np.float32), (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    return np.ascontiguousarray(((resized / 255 - MEAN) / STD).transpose(2, 0, 1))


RESIZE = v2.Resize((SIZE, SIZE), interpolation=v2.InterpolationMode.BILINEAR, antialias=False)
TO_FLOAT = v2.ToDtype(torch.float32, scale=True)
NORMALIZE = v2.Normalize(mean=MEAN.tolist(), std=STD.tolist())


def torchvision_u8(image: np.ndarray) -> np.ndarray:
    x = torch.from_numpy(image).permute(2, 0, 1)
    return NORMALIZE(TO_FLOAT(RESIZE(x))).contiguous().numpy()


def torchvision_f32(image: np.ndarray) -> np.ndarray:
    x = torch.from_numpy(image).permute(2, 0, 1).to(torch.float32)
    return NORMALIZE(RESIZE(x) / 255).contiguous().numpy()


LIBRARIES = {
    "OpenCV Python, 8-bit resize": opencv_u8,
    "OpenCV Python, float resize": opencv_f32,
    "torchvision v2, 8-bit resize": torchvision_u8,
    "torchvision v2, float resize": torchvision_f32,
}
NAV = "Navigation & Replay (asl-rgb-bilinear-v1)"


def time_library(method, images: list[np.ndarray]) -> tuple[list[list[int]], list[np.ndarray]]:
    times, outputs = [], []
    for image in images:
        for _ in range(WARMUP):
            out = method(image)
        row = []
        for _ in range(REPEATS):
            start = time.perf_counter_ns()
            out = method(image)
            row.append(time.perf_counter_ns() - start)
        times.append(row)
        outputs.append(out)
    return times, outputs


def time_binary(command: list[str], frame_file: Path, out: Path, tag: str):
    times_file, tensor_file = out / f"{tag}-times.txt", out / f"{tag}-tensors.bin"
    subprocess.run(
        [*command, str(frame_file), str(WARMUP), str(REPEATS), str(times_file), str(tensor_file)],
        check=True,
    )
    times = [[int(v) for v in line.split()] for line in times_file.read_text().splitlines()]
    flat = np.fromfile(tensor_file, dtype=np.float32).reshape(-1, 3, SIZE, SIZE)
    return times, list(flat)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("zip", type=Path)
    parser.add_argument("timing_binary", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--opencv", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="first N frames only, for a quick check")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    torch.set_num_threads(1)
    images = frames(args.zip)[: args.limit]
    frame_file = args.out / "frames.bin"
    with frame_file.open("wb") as handle:
        for image in images:
            h, w, _ = image.shape
            handle.write(np.array([w, h], dtype=np.uint32).tobytes())
            handle.write(np.ascontiguousarray(image).tobytes())
    binaries = {
        NAV: [str(args.timing_binary)],
        "OpenCV C++, 8-bit resize": [str(args.opencv), "u8"],
        "OpenCV C++, float resize": [str(args.opencv), "f32"],
    }
    methods = [*binaries, *LIBRARIES]
    times: dict[str, list[list[int]]] = {m: [[] for _ in images] for m in methods}
    outputs: dict[str, list[np.ndarray]] = {}
    rng = random.Random(SEED)
    for round_index in range(ROUNDS):
        order = methods[:]
        rng.shuffle(order)
        for method in order:
            if method in binaries:
                tag = f"method{methods.index(method)}"
                got, out = time_binary(binaries[method], frame_file, args.out, tag)
            else:
                got, out = time_library(LIBRARIES[method], images)
            for k, row in enumerate(got):
                times[method][k] += row
            if method in outputs:
                same = all(np.array_equal(a, b) for a, b in zip(outputs[method], out, strict=True))
                if not same:
                    raise SystemExit(f"{method} gave different outputs in round {round_index}")
            outputs[method] = out
        print(f"round {round_index + 1}/{ROUNDS}", flush=True)
    reference = [contract(image) for image in images]
    median = {m: np.array([np.median(row) for row in times[m]]) for m in methods}
    rng_np = np.random.default_rng(SEED)
    draws = rng_np.integers(0, len(images), size=(BOOTSTRAP_DRAWS, len(images)))
    rows = {}
    for method in methods:
        ratio = median[method] / median[NAV]
        log_ratio = np.log(ratio)
        boot = np.exp(log_ratio[draws].mean(axis=1))
        to_nav = [float(np.abs(a - b).max()) for a, b in zip(outputs[method], outputs[NAV], strict=True)]
        to_contract = [float(np.abs(a - b).max()) for a, b in zip(outputs[method], reference, strict=True)]
        rows[method] = {
            "median_ms_per_frame": round(float(np.median(median[method])) / 1e6, 4),
            "time_ratio_to_nav": round(float(np.exp(log_ratio.mean())), 4),
            "time_ratio_to_nav_95": [round(float(np.quantile(boot, q)), 4) for q in (0.025, 0.975)],
            "frames_bit_identical_to_nav": int(
                sum(np.array_equal(a, b) for a, b in zip(outputs[method], outputs[NAV], strict=True))
            ),
            "frames_bit_identical_to_contract": int(
                sum(np.array_equal(a, b) for a, b in zip(outputs[method], reference, strict=True))
            ),
            "frames_within_tolerance_of_contract": int(sum(d <= TOLERANCE for d in to_contract)),
            "max_abs_difference_to_nav": float(max(to_nav)),
            "max_abs_difference_to_contract": float(max(to_contract)),
        }
    ranked = sorted(methods, key=lambda m: rows[m]["time_ratio_to_nav"])
    exact = [m for m in ranked if rows[m]["frames_within_tolerance_of_contract"] == len(images)]
    result = {
        "protocol": "native/PREP_HEAD_TO_HEAD_PROTOCOL.md",
        "frames": len(images),
        "frame_size": list(images[0].shape[:2][::-1]),
        "rounds": ROUNDS,
        "repeats_per_round": REPEATS,
        "methods": rows,
        "rank_by_time": ranked,
        "rank_among_methods_meeting_contract": exact,
        "nav_first_among_contract": bool(exact) and exact[0] == NAV,
        "platform": {
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv_python": cv2.__version__,
            "opencv_cpp": subprocess.run(
                ["pkg-config", "--modversion", "opencv4"], capture_output=True, text=True
            ).stdout.strip(),
            "torch": torch.__version__,
            "torchvision": torchvision.__version__,
            "threads": 1,
        },
    }
    args.result.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
