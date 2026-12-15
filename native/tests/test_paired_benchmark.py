"""Paired benchmark end to end on synthetic fixtures (requires an ORT build).

Checks that identical binaries pass exact parity and produce a well-formed
report, and that a candidate whose outputs differ is refused (the parity gate
can fail for the reason it exists).
"""

import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tools"))
import make_open_workload
import paired_benchmark


def main(binary):
    model = root / "tests/fixtures/channel_means.onnx"
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        manifest = make_open_workload.write_workload(tmp / "wl", frames=3, width=96, height=40)
        again = make_open_workload.write_workload(tmp / "wl2", frames=3, width=96, height=40)
        assert manifest.read_bytes() == again.read_bytes(), "workload not deterministic"

        report = paired_benchmark.benchmark(
            binary, binary, manifest, model, digest, tmp / "same",
            pairs=6, warmup=1, seed=11,
        )
        assert report["all_measured_runs_exact_parity"]
        assert len(report["pair_results"]) == 6 and len(report["runs"]) == 14
        assert sorted(report["orders"]) == ["AB"] * 3 + ["BA"] * 3
        wall = report["whole_process_wall"]
        assert wall["pairs"] == 6 and wall["median_ci"] is not None
        assert set(report["stage_totals"]) == set(paired_benchmark.STAGES)
        saved = json.loads((tmp / "same/report.json").read_text())
        assert saved["seed"] == 11 and saved["identities"]["model"] == digest

        # A wrapper that silently switches contract changes the outputs.
        wrapper = tmp / "changed-candidate"
        wrapper.write_text(
            "#!/usr/bin/env python3\nimport os, sys\n"
            "args = sys.argv[1:]\n"
            "i = args.index('--preprocessing')\n"
            "args[i + 1] = 'asl-rgb-bilinear-v1'\n"
            f"os.execv({str(Path(binary).resolve())!r}, [{str(Path(binary).resolve())!r}] + args)\n"
        )
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
        try:
            paired_benchmark.benchmark(
                binary, wrapper, manifest, model, digest, tmp / "changed",
                pairs=6, warmup=0, seed=3,
            )
        except ValueError as error:
            assert "differ" in str(error), error
        else:
            raise AssertionError("changed outputs were accepted as a paired benchmark")
        failed = json.loads((tmp / "changed/failed.json").read_text())
        assert failed["completed_runs"][-1]["exact_parity_with_reference"] is False

        # Two different model files (here: same graph, renamed) in the two arms.
        renamed = tmp / "renamed.onnx"
        data = model.read_bytes()
        assert b"infrastructure-fixture" in data
        renamed.write_bytes(data.replace(b"infrastructure-fixture", b"infrastructure-fixturX"))
        renamed_sha = hashlib.sha256(renamed.read_bytes()).hexdigest()
        report = paired_benchmark.benchmark(
            binary, binary, manifest, model, digest, tmp / "two-models",
            pairs=6, warmup=0, seed=5, candidate_model=renamed,
            candidate_model_sha=renamed_sha, candidate_graph_optimization="extended",
        )
        assert report["all_measured_runs_exact_parity"]
        assert report["identities"]["candidate_model"] == renamed_sha
        assert report["candidate_graph_optimization"] == "extended"
        assert "own first run" in report["parity_rule"]
        try:
            paired_benchmark.benchmark(
                binary, binary, manifest, model, digest, tmp / "two-models-bad",
                pairs=6, candidate_model=renamed, candidate_model_sha="0" * 64,
            )
        except ValueError as error:
            assert "candidate model" in str(error)
        else:
            raise AssertionError("wrong candidate model hash accepted")

        for bad in ({"pairs": 5}, {"warmup": 11}, {"confidence": 1.0}):
            try:
                paired_benchmark.benchmark(
                    binary, binary, manifest, model, digest, tmp / f"bad{len(os.listdir(tmp))}",
                    **bad,
                )
            except ValueError:
                pass
            else:
                raise AssertionError(f"invalid setting accepted: {bad}")
        try:
            paired_benchmark.benchmark(
                binary, binary, manifest, model, "0" * 64, tmp / "wrongsha", pairs=6
            )
        except ValueError as error:
            assert "SHA-256" in str(error)
        else:
            raise AssertionError("wrong model hash accepted")
    print("paired benchmark workflow checks passed")


if __name__ == "__main__":
    main(sys.argv[1])
