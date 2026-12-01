"""Run the included synthetic recording twice and demonstrate a detected fault."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path

from compare import compare, load
import compare_configurations
from faults import inject
from kitti_adapter import snapshot

MODEL_SHA = "436aa6e3a86b7d5d82af06c55060eb0ca3d8ca07cc60879d05fcd39e446130a0"


def exact_repeat_passed(comparison):
    """Require the same ordered frames, identities and values; exclude latency."""
    return not any(
        comparison[key] for key in ("missing", "extra", "reordered", "changed_frames")
    )


def example(binary, output):
    binary, output = Path(binary).resolve(), Path(output)
    native = Path(__file__).resolve().parents[1]
    output.mkdir()  # Never overwrite a previous example/report.
    manifest = native / "examples/synthetic/manifest.tsv"
    model = native / "tests/fixtures/channel_means.onnx"
    manifest_bytes = snapshot(manifest, 2_000_000)
    recording_sha = hashlib.sha256(manifest_bytes).hexdigest()
    reader = csv.DictReader(io.StringIO(manifest_bytes.decode()), delimiter="\t")
    if reader.fieldnames != ["frame_id", "timestamp_ns", "path", "sha256"]:
        raise ValueError("invalid example manifest header")
    expected = [
        (row["frame_id"], int(row["timestamp_ns"]), row["sha256"])
        for row in reader
    ]
    expected_ids = [row[0] for row in expected]
    if not expected_ids or len(expected_ids) != len(set(expected_ids)):
        raise ValueError("example manifest requires nonempty unique frame identities")
    records = {}
    for name in ("baseline", "candidate"):
        result = output / (name + ".jsonl")
        subprocess.run(
            [
                str(binary),
                "run",
                str(manifest),
                "--model",
                str(model),
                "--model-sha",
                MODEL_SHA,
                "--out",
                str(result),
            ],
            check=True,
        )
        for suffix in (".partial", ".lock"):
            residue = Path(str(result) + suffix)
            if residue.exists() or residue.is_symlink():
                raise ValueError(
                    f"example {name} output cleanup incomplete; preserved {residue}"
                )
        records[name] = load(result)
        observed = [
            (row["frame_id"], row["timestamp_ns"], row["input_sha256"])
            for row in records[name]
        ]
        if observed != expected or any(
            row["recording_sha256"] != recording_sha
            or row["model_sha256"] != MODEL_SHA
            for row in records[name]
        ):
            raise ValueError(f"example {name} output does not match the ordered manifest/model")
    baseline = records["baseline"]
    repeated = compare(baseline, records["candidate"], atol=0, rtol=0)
    if not exact_repeat_passed(repeated):
        differences = {
            key: repeated[key]
            for key in ("missing", "extra", "reordered", "changed_frames")
        }
        raise ValueError(f"example replay did not repeat exactly: {differences}")
    fault = inject(
        output / "baseline.jsonl", output / "fault", "result", "numeric", delta=0.25
    )
    changed = compare(baseline, load(fault), atol=0, rtol=0)
    if not changed["changed_frames"]:
        raise ValueError("example expected a detected numerical fault")

    # Execute both supported preprocessing contracts using the existing comparison
    # workflow, not a record-only mutation. Keep its inputs, outputs and report.
    executed = compare_configurations.run(
        binary,
        manifest,
        model,
        MODEL_SHA,
        output / "configurations",
        "asl-imagenet-center-v1",
        "asl-rgb-bilinear-v1",
    )
    differences = executed["comparison"]
    if (
        [row["frame_id"] for row in differences["frames"]] != expected_ids
        or differences["missing"]
        or differences["extra"]
        or differences["reordered"]
        or not differences["changed_frames"]
        or not all(
            "preprocessing" in row["identity_differences"]
            for row in differences["frames"]
        )
    ):
        raise ValueError("example expected aligned, independently executed preprocessing identities")
    report = {
        "schema": "asl-example-v1",
        "synthetic_only": True,
        "exact_repeat": repeated,
        "injected_fault": changed,
        "fault_scope": "record-only numerical perturbation; not a retrained model result",
        "executed_configuration_comparison": {
            "baseline": "asl-imagenet-center-v1",
            "candidate": "asl-rgb-bilinear-v1",
            "changed_frames": differences["changed_frames"],
            "numerically_changed_frames": [
                row["frame_id"] for row in differences["frames"] if row["numerical_changed"]
            ],
            "report": "configurations/report.json",
            "comparison": "configurations/comparison.json",
            "scope": "two actual CPU inference executions; synthetic data, no accuracy labels",
        },
    }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    try:
        r = example(a.binary, a.output)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        p.exit(2, f"example failed: {e}\n")
    print(
        json.dumps(
            {
                "exact_repeat_passed": exact_repeat_passed(r["exact_repeat"]),
                "fault_frames": r["injected_fault"]["changed_frames"],
                "report": str(a.output / "report.json"),
            }
        )
    )


if __name__ == "__main__":
    main()
