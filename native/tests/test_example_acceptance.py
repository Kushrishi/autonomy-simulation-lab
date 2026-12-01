"""Source-only example acceptance checks; replay execution is a test double."""

import copy
import csv
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import example
from compare import compare
from test_faults import record


class ExampleAcceptance(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.output = Path(self.temporary.name) / "example"
        native = Path(__file__).resolve().parents[1]
        manifest = (native / "examples/synthetic/manifest.tsv").read_bytes()
        rows = csv.DictReader(io.StringIO(manifest.decode()), delimiter="\t")
        model_sha = hashlib.sha256(
            (native / "tests/fixtures/channel_means.onnx").read_bytes()
        ).hexdigest()
        self.baseline = []
        for frame in rows:
            row = record(frame["frame_id"], int(frame["timestamp_ns"]))
            row["input_sha256"] = frame["sha256"]
            row["recording_sha256"] = hashlib.sha256(manifest).hexdigest()
            row["model_sha256"] = model_sha
            self.baseline.append(row)
        self.candidate = copy.deepcopy(self.baseline)
        self.calls = []
        self.residue = None

        configured = copy.deepcopy(self.baseline)
        for row in configured:
            row["preprocessing"] = "asl-imagenet-center-v1"
        self.configuration_result = {"comparison": compare(self.baseline, configured)}

    def completed_replay(self, command, **kwargs):
        """Write schema-valid fixtures without executing or measuring inference."""
        output = Path(command[command.index("--out") + 1])
        self.calls.append(output.stem)
        rows = self.baseline if output.stem == "baseline" else self.candidate
        output.write_text("".join(json.dumps(row) + "\n" for row in rows))
        if self.residue and output.stem == self.residue[0]:
            path = Path(str(output) + self.residue[1])
            if self.residue[2] == "file":
                path.write_bytes(b"preserve diagnostic bytes")
            elif self.residue[2] == "directory":
                path.mkdir()
            else:
                path.symlink_to("absent-output-target")
        return subprocess.CompletedProcess(command, 0)

    def invoke(self):
        with patch.object(example.subprocess, "run", self.completed_replay), patch.object(
            example.compare_configurations, "run", return_value=self.configuration_result
        ) as configured:
            self.configured = configured
            return example.example(
                Path(self.temporary.name) / "test-double", self.output
            )

    def assert_failed_before_configuration(self):
        self.configured.assert_not_called()
        self.assertFalse((self.output / "report.json").exists())
        self.assertFalse((self.output / "fault").exists())
        self.assertTrue((self.output / "baseline.jsonl").is_file())

    def test_identical_results_pass_and_latency_can_vary(self):
        self.candidate[0]["latency_ms"]["total"] += 1
        report = self.invoke()
        self.assertEqual(self.calls, ["baseline", "candidate"])
        self.configured.assert_called_once()
        self.assertFalse(report["exact_repeat"]["changed_frames"])
        self.assertFalse(report["exact_repeat"]["missing"])
        self.assertFalse(report["exact_repeat"]["extra"])
        self.assertFalse(report["exact_repeat"]["reordered"])
        self.assertEqual(report["injected_fault"]["changed_frames"], ["f0"])
        self.assertEqual(json.loads((self.output / "report.json").read_text()), report)

    def test_missing_frame_is_not_an_exact_repeat(self):
        self.candidate.pop()
        with self.assertRaisesRegex(ValueError, "does not match the ordered manifest/model"):
            self.invoke()
        self.assert_failed_before_configuration()

    def test_extra_frame_is_not_an_exact_repeat(self):
        self.candidate.append(record("f2", 3))
        with self.assertRaisesRegex(ValueError, "does not match the ordered manifest/model"):
            self.invoke()
        self.assert_failed_before_configuration()

    def test_reordered_frames_are_not_an_exact_repeat(self):
        self.candidate.reverse()
        with self.assertRaisesRegex(ValueError, "does not match the ordered manifest/model"):
            self.invoke()
        self.assert_failed_before_configuration()

    def test_changed_values_are_not_an_exact_repeat(self):
        self.candidate[0]["output"][0] += 0.125
        with self.assertRaisesRegex(ValueError, "did not repeat exactly"):
            self.invoke()
        self.assert_failed_before_configuration()

    def test_changed_identity_is_not_an_exact_repeat(self):
        self.candidate[0]["model_sha256"] = "4" * 64
        with self.assertRaisesRegex(ValueError, "does not match the ordered manifest/model"):
            self.invoke()
        self.assert_failed_before_configuration()

    def test_identically_truncated_replays_fail_against_manifest(self):
        self.baseline.pop()
        self.candidate.pop()
        with self.assertRaisesRegex(ValueError, "baseline output does not match"):
            self.invoke()
        self.assert_failed_before_configuration()
        self.assertEqual(self.calls, ["baseline"])
        retained = (self.output / "baseline.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(row)["frame_id"] for row in retained], ["f0"])

    def test_matching_but_wrong_input_identities_fail_against_manifest(self):
        for key, value in (
            ("timestamp_ns", 100),
            ("input_sha256", "4" * 64),
            ("recording_sha256", "4" * 64),
            ("model_sha256", "4" * 64),
        ):
            with self.subTest(key=key):
                self.output = Path(self.temporary.name) / key
                self.calls = []
                previous = self.baseline[0][key]
                self.baseline[0][key] = value
                self.candidate[0][key] = value
                with self.assertRaisesRegex(ValueError, "baseline output does not match"):
                    self.invoke()
                self.assert_failed_before_configuration()
                self.assertEqual(self.calls, ["baseline"])
                self.baseline[0][key] = previous
                self.candidate[0][key] = previous

    def test_executed_configuration_comparison_requires_full_manifest(self):
        baseline = self.baseline[:1]
        configured = copy.deepcopy(baseline)
        configured[0]["preprocessing"] = "asl-imagenet-center-v1"
        self.configuration_result = {"comparison": compare(baseline, configured)}
        with self.assertRaisesRegex(ValueError, "aligned, independently executed"):
            self.invoke()
        self.assertEqual(self.calls, ["baseline", "candidate"])
        self.configured.assert_called_once()
        self.assertFalse((self.output / "report.json").exists())

    def test_incomplete_output_is_preserved_and_rejected(self):
        for stage in ("baseline", "candidate"):
            for suffix, kind in (
                (".partial", "file"),
                (".lock", "directory"),
                (".partial", "symlink"),
                (".lock", "symlink"),
            ):
                with self.subTest(stage=stage, suffix=suffix, kind=kind):
                    self.output = Path(self.temporary.name) / (
                        stage + suffix + "-" + kind
                    )
                    self.calls = []
                    self.residue = (stage, suffix, kind)
                    with self.assertRaisesRegex(ValueError, "output cleanup incomplete"):
                        self.invoke()
                    self.assert_failed_before_configuration()
                    expected = (
                        ["baseline"]
                        if stage == "baseline"
                        else ["baseline", "candidate"]
                    )
                    self.assertEqual(self.calls, expected)
                    residue = self.output / (stage + ".jsonl" + suffix)
                    self.assertTrue(residue.exists() or residue.is_symlink())
                    if kind == "file":
                        self.assertEqual(
                            residue.read_bytes(), b"preserve diagnostic bytes"
                        )
                    elif kind == "symlink":
                        self.assertEqual(
                            residue.readlink(), Path("absent-output-target")
                        )
                    self.assertTrue((self.output / (stage + ".jsonl")).is_file())

    def test_existing_output_is_not_replaced(self):
        self.output.mkdir()
        saved = self.output / "keep.txt"
        saved.write_text("existing evidence")
        with self.assertRaises(FileExistsError):
            self.invoke()
        self.assertEqual(saved.read_text(), "existing evidence")
        self.assertEqual(self.calls, [])
        self.configured.assert_not_called()


if __name__ == "__main__":
    unittest.main()
