"""Offline checks with fabricated data only. No Docker or workflow execution."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import yaml

from ci import measure
from ci.export import export
from ci.measure import classify, cpu_percent, snapshot, PROFILES, STEPS
from sayagain.models import EvalReport


class RunnerFeasibilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.raw = root / "raw"
        self.run = self.raw / "20261220T123456Z-0123456789"
        self.out = root / "export"
        self.run.mkdir(parents=True)
        self.out.mkdir()
        self.report = dict(
            schema_version=2, status="completed", stage="finished", run_id=self.run.name,
            run_directory="/private", started_at="2026-12-20T12:34:56+00:00", caller_prompt_version="3",
            judge_prompt_version="3", scenario_name="de_clear_formal_reschedule",
            configuration={"sut": "private"}, error="private", warnings=["private"],
            metrics={"task_completion_status": "failed", "task_completion_turn_ids": ["t002"],
                     "slot_check": {
                "status": "contradicted", "reason": "private"}},
            transcript={"turns": [
                dict(speaker="caller", timestamp_ms=0, text="Hallo",
                     state="sent", audio_file="turn00_caller.wav"),
                dict(speaker="bot", timestamp_ms=5, text="Guten Tag", audio_file="turn00_sut.wav"),
            ]})
        (self.run / "run.log").write_text("private")
        (self.raw / "preparation-test.json").write_text(json.dumps(
            dict(stage="finished", status="ready", sut="private")))

    def save(self):
        (self.run / "evaluation.json").write_text(json.dumps(self.report))

    def clips(self):
        for name, rate in [("turn00_caller.wav", 22050), ("turn00_sut.wav", 16000)]:
            path = self.run / name
            with wave.open(str(path), "wb") as target:
                target.setparams((1, 2, rate, 0, "NONE", ""))
                target.writeframes(b"\x00\x40" * 100)
            if rate == 16000:
                data = bytearray(path.read_bytes())
                data[4:8] = data[40:44] = b"\xff" * 4
                path.write_bytes(data)

    def test_completed_failed_task_and_piped_audio(self):
        self.save()
        self.clips()
        self.assertTrue(export(self.raw, self.out))
        self.assertEqual({p.name for p in self.out.iterdir()}, {
            "evaluation.json", "preparation.json", "turn00_caller.wav", "turn00_sut.wav"})
        for path in self.out.iterdir():
            self.assertNotIn(b"private", path.read_bytes())
        report = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
        self.assertEqual(report.metrics.task_completion_status, "failed")
        self.assertEqual(report.metrics.task_completion_turn_ids, ["t002"])
        with wave.open(str(self.out / "turn00_sut.wav")) as audio:
            self.assertEqual(audio.getnframes(), 100)

    def test_redacted_turn_is_never_copied(self):
        self.clips()
        turn = self.report["transcript"]["turns"][0]
        for field in ("text", "tts_input_text", "sut_transcription"):
            with self.subTest(field=field):
                turn[field] = "Hallo https://private"
                self.save()
                self.assertFalse(export(self.raw, self.out))
                report = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
                self.assertNotIn("private", report.model_dump_json())
                self.assertIsNone(report.transcript.turns[0].audio_file)
                self.assertFalse((self.out / "turn00_caller.wav").exists())
                self.assertTrue((self.out / "turn00_sut.wav").exists())
                self.assertIn("withheld", report.warnings[0])
                turn[field] = "Hallo"

    def test_invalid_preparation_does_not_block_recovery(self):
        self.clips()
        for status, raw in [("completed", "{"), ("running", "{}"), ("timeout", "null")]:
            with self.subTest(status=status):
                self.report.update(status=status)
                self.save()
                (self.raw / "preparation-test.json").write_text(raw)
                self.assertEqual(export(self.raw, self.out), status == "completed")
                report = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
                self.assertEqual(report.status, status)
                self.assertTrue((self.out / "turn00_caller.wav").exists())
                self.assertIn("invalid_preparation", (self.out / "preparation.json").read_text())

    def test_malformed_chunk_isolated(self):
        self.clips()
        self.save()
        (self.run / "turn00_caller.wav").write_bytes(
            b"RIFF"+(12).to_bytes(4, "little")+b"WAVEJUNK"+(999).to_bytes(4, "little"))
        self.assertFalse(export(self.raw, self.out))
        report = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
        self.assertIsNone(report.transcript.turns[0].audio_file)
        self.assertTrue((self.out / "turn00_sut.wav").exists())

    def test_reject_unsafe_metadata_before_copy(self):
        self.clips()
        cases = [(self.report, key, "private") for key in
                 ("stage", "status", "started_at", "ended_at", "caller_prompt_version",
                  "judge_prompt_version", "termination_reason")]
        cases.extend([
            (self.report["transcript"]["turns"][0], "id", "private"),
            (self.report["metrics"], "task_completion_turn_ids", ["t099"]),
            (self.report["metrics"]["slot_check"], "turn_id", "t001"),
            (self.report["metrics"]["slot_check"], "status", "private"),
        ])
        for obj, key, value in cases:
            with self.subTest(key=key):
                original = obj.copy()
                obj[key] = value
                self.save()
                with self.assertRaises(ValueError):
                    export(self.raw, self.out)
                self.assertFalse((self.out / "evaluation.json").exists())
                self.assertFalse(any(self.out.glob("*.wav")))
                obj.clear()
                obj.update(original)

    def test_partial_checkpoint_and_path_rejection(self):
        self.report.update(status="running", metrics={})
        self.report["transcript"]["turns"][0]["audio_file"] = "../outside.wav"
        (self.run / "turn00_sut.wav").symlink_to("run.log")
        self.save()
        self.assertFalse(export(self.raw, self.out))
        report = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
        self.assertIsNone(report.metrics.task_completion_status)
        self.assertEqual(report.status, "running")
        self.assertTrue(all(t.audio_file is None for t in report.transcript.turns))

    def test_reject_other_scenarios(self):
        self.report["scenario_name"] = "other"
        self.save()
        with self.assertRaises(ValueError):
            export(self.raw, self.out)
        self.assertFalse((self.out / "evaluation.json").exists())

    def test_stage_budget_boundaries(self):
        normal = (100, 75, 100, 200, measure.RESERVE * 2)
        low = (*normal[:4], measure.RESERVE - 1)
        for label, samples, elapsed, launches in [
            ("disk_reserve", [low, low], 0, 0),
            ("disk_reserve", [normal, normal, low], 1, 1),
            ("disk_reserve", [normal, normal, normal, low], 1, 1),
            ("time_budget", [normal] * 3, 900, 1),
        ]:
            with self.subTest(label=label, samples=samples), tempfile.TemporaryDirectory(dir=".") as d:
                env = dict(PROFILE="reference", RUNNER_TEMP=d, OUTPUT_DIR=str(Path(d)/"raw"),
                           EVALUATOR_REVISION="test", SUT_REVISION="test", CALL_TIMEOUT_SECONDS="450")
                with (patch.object(measure.os, "environ", env),
                      patch.object(measure, "snapshot", side_effect=samples),
                      patch.object(measure.time, "sleep"),
                      patch.object(measure.time, "monotonic", side_effect=[0,0,0]+[elapsed]*6),
                      patch.object(measure.subprocess, "Popen") as launch,
                      patch.object(measure.os, "killpg") as kill):
                    launch.return_value.stdout = io.BytesIO()
                    launch.return_value.poll.return_value = launch.return_value.returncode = 0
                    with self.assertRaises(SystemExit):
                        measure.main()
                    self.assertEqual(launch.call_count, launches)
                    kill.assert_not_called()
                summary = json.loads((Path(d)/"feasibility/summary.json").read_text())
                self.assertEqual(list(summary["stages"].values())[-1]["stopped_by"], label)
                self.assertEqual(summary["timeouts_seconds"]["call"], 450)
                self.assertEqual(summary["timeouts_seconds"]["judge"], 120)

    def test_host_accounting(self):
        with patch("ci.measure.Path.read_text", side_effect=[
            "cpu 10 5 5 65 10 1 2 2 10 0", "MemTotal: 8192 kB\nMemAvailable: 2048 kB"
        ]), patch("ci.measure.shutil.disk_usage") as disk:
            disk.return_value.used = 100
            disk.return_value.free = 300
            sample = snapshot()
        self.assertEqual(sample, (100, 75, 6144 * 1024, 100, 300))
        self.assertEqual(cpu_percent(sample, (300, 125)), 75)
        self.assertIsNone(cpu_percent(sample, sample))

    def test_diagnostics(self):
        signals = set()
        classify(io.BytesIO(b"private\nNo space left on device\nTimeout: private"), signals)
        self.assertEqual(signals, {"disk_full", "timeout"})

    def test_manual_job_contract(self):
        path = Path(".github/workflows/runner-feasibility.yml")
        spec = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(list(spec["on"]), ["workflow_dispatch"])
        options = spec["on"]["workflow_dispatch"]["inputs"]["profile"]["options"]
        self.assertEqual(set(options), set(PROFILES))
        job = spec["jobs"]["measure"]
        self.assertEqual(job["timeout-minutes"], "20")
        with patch.object(measure.os, "environ", {}):
            limits = measure.configure_timeouts()
        self.assertEqual(limits["job"], int(job["timeout-minutes"]) * 60)
        self.assertEqual(limits["measurement_step"], int(job["steps"][2]["timeout-minutes"]) * 60)
        self.assertEqual(job["runs-on"], "ubuntu-latest")
        self.assertEqual(job["steps"][-1]["with"]["path"], "${{ runner.temp }}/feasibility/")
        self.assertEqual([name for name, _ in STEPS], ["build", "startup", "prepare", "evaluate"])
        self.assertIn("scenarios/de_clear_formal.yaml", STEPS[-1][1])
