"""fidelity.py: agreement between two models' replay outputs, and the check-first ranking."""

import json
import math
import sys
from pathlib import Path

import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fidelity  # noqa: E402


def record(frame, output, input_sha="a" * 64):
    order = sorted(range(len(output)), key=lambda i: (-output[i], i))
    return {
        "schema": "asl-replay-v1",
        "frame_id": frame,
        "timestamp_ns": 1,
        "input_sha256": input_sha,
        "recording_sha256": "b" * 64,
        "model_sha256": "c" * 64,
        "preprocessing": "asl-imagenet-center-v1",
        "runtime": "1.30.0",
        "provider": "CPUExecutionProvider",
        "threads": 1,
        "graph_optimization": "extended",
        "dtype": "float32",
        "output_shape": [1, len(output)],
        "output": output,
        "top_indices": order[:5],
        "latency_ms": {"decode": 1, "preprocess": 1, "inference": 1, "total": 3},
    }


def test_clopper_pearson_matches_known_values():
    low, high = fidelity.clopper_pearson(95, 100)
    assert math.isclose(low, 0.887165, abs_tol=1e-5)
    assert math.isclose(high, 0.983568, abs_tol=1e-5)
    assert fidelity.clopper_pearson(0, 10)[0] == 0.0
    assert fidelity.clopper_pearson(10, 10)[1] == 1.0


def test_auroc():
    assert fidelity.auroc([0.1, 0.2, 0.9, 0.8], [False, False, True, True]) == 1.0
    assert fidelity.auroc([0.5, 0.5], [False, True]) == 0.5
    assert fidelity.auroc([1, 2], [False, False]) is None


def test_low_margin_frames_are_ranked_first():
    ref, cand = [], []
    for i in range(40):
        sure = i % 4 != 0
        out = [5.0, 1.0, 0.0, 0.0, 0.0, 0.0] if sure else [1.0, 0.98, 0.0, 0.0, 0.0, 0.0]
        ref.append(record(f"f{i:02d}", out))
        flipped = out if sure else [out[1], out[0], *out[2:]]
        cand.append(record(f"f{i:02d}", flipped))
    rows = fidelity.frame_rows(ref, cand, "r")
    result = fidelity.assess(rows, min_agreement=0.95)
    assert result["frames_changed"] == 10
    assert result["review_ranking"]["auroc_for_changed_frames"] == 1.0
    assert result["limit"]["status"] == "shown violated"
    assert all(not item["agree"] for item in result["check_first"][:10])


def refused(ref, cand):
    try:
        fidelity.frame_rows(ref, cand, "r")
    except ValueError:
        return True
    return False


def test_mismatched_inputs_are_refused():
    assert refused([record("a", [1.0, 0.0])], [record("b", [1.0, 0.0])])
    assert refused([record("a", [1.0, 0.0])], [record("a", [1.0, 0.0], input_sha="d" * 64)])


def test_cli():
    tmp_path = Path(tempfile.mkdtemp())
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text("".join(json.dumps(record(f"f{i}", [2.0, 1.0])) + "\n" for i in range(30)))
    b.write_text("".join(json.dumps(record(f"f{i}", [2.0, 1.0])) + "\n" for i in range(30)))
    out = tmp_path / "f.json"
    sys.argv = ["fidelity", str(a), str(b), "--min-agreement", "0.8", "--json", str(out)]
    assert fidelity.main() == 0
    assert json.loads(out.read_text())["limit"]["status"] == "shown met"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("fidelity tests passed")
