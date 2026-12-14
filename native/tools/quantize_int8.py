"""Make an 8-bit version of an ONNX image model, calibrated on real frames.

Static post-training quantization with ONNX Runtime's quantizer: weights are
stored as signed 8-bit integers per output channel, activations as unsigned
8-bit integers with ranges measured on calibration frames, and the result is a
QDQ model that ONNX Runtime runs with integer kernels when graph optimization
is at least "extended" (``asl-replay run ... --graph-optimization extended``).

Calibration frames go through the same ``asl-imagenet-center-v1`` geometry as
the native runner, using the Pillow reference in tests/ (checked against the
C++ preprocessing to 1e-6). Use frames from recordings you will NOT evaluate
on, or the fidelity check flatters the quantized model.

    python3 native/tools/quantize_int8.py MODEL.onnx CAL_MANIFEST.tsv [CAL_MANIFEST.tsv ...] \
        --out model-int8.onnx [--method percentile] [--keep-float Conv_0 Gemm_104]

Writes the model and ``<out>.json`` with the source and output hashes, every
calibration frame's hash and the quantizer settings. Requires onnxruntime,
onnx, numpy and Pillow.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image

MEAN = np.array((0.485, 0.456, 0.406), dtype=np.float32)
STD = np.array((0.229, 0.224, 0.225), dtype=np.float32)


def sha256(path: Path) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def center_tensor(path: Path) -> np.ndarray:
    """asl-imagenet-center-v1 via Pillow: shortest side 256, center 224, ImageNet norm."""
    image = Image.open(path).convert("RGB")
    w, h = image.size
    ratio = 256 / min(w, h)
    rw, rh = round(w * ratio), round(h * ratio)
    resized = image.resize((rw, rh), Image.Resampling.BILINEAR)
    left, top = rw // 2 - 112, rh // 2 - 112
    crop = np.asarray(resized.crop((left, top, left + 224, top + 224)), dtype=np.float32)
    x = ((crop / 255.0 - MEAN) / STD).astype(np.float32)
    return x.transpose(2, 0, 1)[None]


def manifest_frames(manifest: Path) -> list[tuple[Path, str]]:
    rows = manifest.read_text().splitlines()
    if not rows or rows[0].split("\t") != ["frame_id", "timestamp_ns", "path", "sha256"]:
        raise ValueError(f"{manifest}: not an asl manifest")
    frames = []
    for line in rows[1:]:
        _, _, rel, digest = line.split("\t")
        path = (manifest.parent / rel).resolve()
        if sha256(path) != digest:
            raise ValueError(f"{path}: hash does not match the manifest")
        frames.append((path, digest))
    return frames


def main() -> int:
    from onnxruntime.quantization import (
        CalibrationDataReader,
        CalibrationMethod,
        QuantFormat,
        QuantType,
        quantize_static,
    )
    from onnxruntime.quantization.shape_inference import quant_pre_process

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("model", type=Path)
    p.add_argument("manifests", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--frames", type=int, default=100, help="calibration frames sampled (seeded)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--method", choices=("minmax", "percentile", "entropy"), default="percentile")
    p.add_argument(
        "--keep-float",
        nargs="*",
        default=[],
        metavar="NODE",
        help="node names to leave in float (for example the first and last layers)",
    )
    a = p.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.out.exists():
        raise SystemExit("output exists; choose a new path")
    frames = [f for m in a.manifests for f in manifest_frames(m)]
    rng = random.Random(a.seed)
    chosen = sorted(rng.sample(frames, min(a.frames, len(frames))), key=lambda f: str(f[0]))
    tensors = [center_tensor(path) for path, _ in chosen]
    input_name = "input"

    class Reader(CalibrationDataReader):
        def __init__(self):
            self.items = iter(tensors)

        def get_next(self):
            x = next(self.items, None)
            return None if x is None else {input_name: x}

    import onnx
    from onnx import version_converter

    # Per-channel weights need DequantizeLinear's axis attribute, added in opset 13.
    source = onnx.load(str(a.model))
    opset = next(o.version for o in source.opset_import if o.domain in ("", "ai.onnx"))
    upgraded = a.out.with_suffix(".opset13.onnx")
    if opset < 13:
        onnx.save(version_converter.convert_version(source, 13), str(upgraded))
    else:
        onnx.save(source, str(upgraded))
    prepared = a.out.with_suffix(".prep.onnx")
    quant_pre_process(str(upgraded), str(prepared))
    upgraded.unlink()
    method = {
        "minmax": CalibrationMethod.MinMax,
        "percentile": CalibrationMethod.Percentile,
        "entropy": CalibrationMethod.Entropy,
    }[a.method]
    extra = {"CalibPercentile": 99.999} if a.method == "percentile" else {}
    quantize_static(
        str(prepared),
        str(a.out),
        Reader(),
        quant_format=QuantFormat.QDQ,
        per_channel=True,
        activation_type=QuantType.QUInt8,
        weight_type=QuantType.QInt8,
        calibrate_method=method,
        nodes_to_exclude=a.keep_float,
        extra_options=extra,
    )
    prepared.unlink()
    import onnxruntime

    record = {
        "schema": "asl-int8-model-v1",
        "source_model_sha256": sha256(a.model),
        "model_sha256": sha256(a.out),
        "bytes": a.out.stat().st_size,
        "source_bytes": a.model.stat().st_size,
        "quantizer": f"onnxruntime {onnxruntime.__version__} quantize_static",
        "format": "QDQ",
        "source_opset": opset,
        "opset": max(opset, 13),
        "weights": "int8 per output channel",
        "activations": "uint8 per tensor",
        "calibration_method": a.method,
        "float_nodes": a.keep_float,
        "calibration_frames": [{"path": str(p_.name), "sha256": d} for p_, d in chosen],
        "calibration_manifests": [
            {"path": f"{m.parent.name}/{m.name}", "sha256": sha256(m)} for m in a.manifests
        ],
        "preprocessing": "asl-imagenet-center-v1 (Pillow reference)",
        "seed": a.seed,
        "run_with": "--graph-optimization extended",
    }
    a.out.with_suffix(a.out.suffix + ".json").write_text(json.dumps(record, indent=1) + "\n")
    print(json.dumps({k: v for k, v in record.items() if k != "calibration_frames"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
