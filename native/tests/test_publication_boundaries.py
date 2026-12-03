"""Reject dangling publication residue using generated records, without inference."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import benchmark
import optimization_probe
from test_faults import record


class PublicationBoundaries(unittest.TestCase):
    def test_wrappers_stop_on_dangling_residue_and_preserve_evidence(self):
        for module in (benchmark, optimization_probe):
            for suffix in (".partial", ".lock"):
                with self.subTest(wrapper=module.__name__, suffix=suffix):
                    with tempfile.TemporaryDirectory() as temporary:
                        root = Path(temporary)
                        binary, manifest, model = [
                            root / name for name in ("runner", "manifest", "model")
                        ]
                        for path in (binary, manifest, model):
                            path.write_bytes(b"synthetic boundary fixture; never executed")
                        model_sha = optimization_probe.digest(model)
                        output = root / "evidence"
                        calls = []

                        def completed_with_residue(command, stdout, stderr):
                            result = Path(command[command.index("--out") + 1])
                            calls.append(result)
                            row = record("fixture", 1)
                            row["latency_ms"]["verify"] = 0.01
                            if "--graph-optimization" in command:
                                row["graph_optimization"] = command[
                                    command.index("--graph-optimization") + 1
                                ]
                            result.write_text(json.dumps(row) + "\n")
                            Path(str(result) + suffix).symlink_to("absent-target")
                            stdout.write_text("test double; no replay executed\n")
                            stderr.write_text("")
                            return {
                                "returncode": 0,
                                "wall_seconds": 1.0,
                                "child_cpu_seconds": 0.0,
                                "peak_child_rss_bytes": 0,
                                "resource_scope": "test double; no measured process",
                            }

                        with patch.object(
                            module, "measured_run", completed_with_residue
                        ):
                            with self.assertRaisesRegex(
                                ValueError, "residue|publication incomplete"
                            ):
                                if module is benchmark:
                                    module.benchmark(
                                        binary, manifest, model, model_sha, 2, output=output
                                    )
                                else:
                                    module.probe(
                                        binary, manifest, model, model_sha, output
                                    )
                        self.assertEqual(len(calls), 1)
                        self.assertTrue(calls[0].is_file())
                        residue = Path(str(calls[0]) + suffix)
                        self.assertTrue(residue.is_symlink())
                        self.assertEqual(residue.readlink(), Path("absent-target"))
                        self.assertFalse((output / "absent-target").exists())
                        self.assertTrue((output / "failed.json").is_file())
                        self.assertFalse((output / "report.json").exists())


if __name__ == "__main__":
    unittest.main()
