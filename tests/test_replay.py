import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path

from replay.__main__ import render, timeline


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root / "run"
        self.run.mkdir()

    def report(self, files, version=2):
        turns = [dict(speaker="caller" if i % 2 == 0 else "bot",
                      timestamp_ms=500+i, audio_file=name, text="Grüße </script><script>bad()")
                 for i, name in enumerate(files)]
        data = dict(schema_version=version, run_directory=".", run_id="run",
                    started_at="now", status="timeout", caller_prompt_version="1",
                    judge_prompt_version="1", transcript=dict(turns=turns),
                    configuration={"unused": "private-trace"})
        (self.run / "evaluation.json").write_text(json.dumps(data))
        return timeline(self.run)

    def wav(self, name, rate, frames):
        path = self.run / name
        with wave.open(str(path), "wb") as file:
            file.setparams((1, 2, rate, frames, "NONE", ""))
            file.writeframes(b"\x00\x40" * frames)
        return path

    def test_duration_and_piped_wav(self):
        self.wav("a.wav", 22050, 11025)
        path = self.wav("b.wav", 16000, 20000)
        raw = bytearray(path.read_bytes())
        raw[4:8] = raw[40:44] = b"\xff" * 4
        path.write_bytes(raw)
        data = self.report(["a.wav", "b.wav"])
        first, second = data["turns"]
        self.assertEqual(second["start"], 0.5)
        self.assertEqual(second["timestamp_ms"], 501)
        self.assertEqual(data["duration"], 1.75)
        self.assertEqual(max(first["peaks"]), 16384)
        with wave.open(io.BytesIO(base64.b64decode(second["audio"]))) as decoded:
            self.assertEqual(decoded.getnframes(), 20000)

    def test_partial_and_unsafe_references(self):
        target = self.wav("../outside.wav", 16000, 8000)
        (self.run / "link.wav").symlink_to(target.resolve())
        path = self.wav("short.wav", 16000, 8000)
        path.write_bytes(path.read_bytes()[:-2])
        self.wav("last.wav", 16000, 4000)
        data = self.report([None, "../outside.wav", "link.wav", "short.wav",
                            "absent.wav", "https://invalid/a.wav", "last.wav"])
        self.assertEqual(data["status"], "timeout")
        self.assertIsNone(data["outcome"])
        self.assertEqual([t["duration"] for t in data["turns"]], [0]*6 + [0.25])
        self.assertEqual(data["turns"][-1]["start"], 0)
        page = render(data)
        self.assertNotIn("</script><script>bad", page)
        self.assertNotIn("private-trace", page)
        self.assertNotIn("https://invalid", page)
        self.assertIn("Grüße", json.loads(page.split('id="data">')[1].split('</script>')[0])
                      ["turns"][0]["text"])

    def test_empty_and_wrong_version(self):
        self.assertEqual(self.report([])["duration"], 0)
        with self.assertRaises(ValueError):
            self.report([], version=1)

    def test_corrupt_chunk_does_not_block_next_clip(self):
        (self.run / "broken.wav").write_bytes(
            b"RIFF"+(12).to_bytes(4, "little")+b"WAVEJUNK"+(999).to_bytes(4, "little"))
        self.wav("ok.wav", 16000, 8000)
        data = self.report(["broken.wav", "ok.wav"])
        self.assertEqual(data["duration"], 0.5)
        self.assertNotIn("audio", data["turns"][0])
        self.assertEqual(data["turns"][1]["start"], 0)

    def test_scripted_provenance_without_flag(self):
        ordinary = self.report([])
        self.assertFalse(ordinary["demo"])
        self.assertFalse(ordinary["synthetic"])
        path = self.run / "evaluation.json"
        report = json.loads(path.read_text())
        report["configuration"]["scripted_demo"] = True
        path.write_text(json.dumps(report))
        self.assertTrue(timeline(self.run)["demo"])
        self.assertTrue(timeline(self.run)["synthetic"])
        report.update(configuration={}, run_id="fictional-demo",
                      caller_prompt_version="demo", judge_prompt_version="demo")
        path.write_text(json.dumps(report))
        self.assertTrue(timeline(self.run)["demo"])

    def test_replay_locale_from_sanitized_scenario_or_scripted_metadata(self):
        self.report([])
        path = self.run / "evaluation.json"
        report = json.loads(path.read_text())
        for locale in ("en-US", "de-DE"):
            report.update(configuration={}, scenario_name=locale[:2] + "_clear_formal_reschedule")
            path.write_text(json.dumps(report))
            self.assertEqual(timeline(self.run)["locale"], locale)
            report.update(configuration={"scripted_demo": True, "locale": locale}, scenario_name=None)
            path.write_text(json.dumps(report))
            self.assertEqual(timeline(self.run)["locale"], locale)
            self.assertTrue(timeline(self.run)["demo"])

    def test_dashboard_projection_excludes_paths_and_escapes_markup(self):
        from replay.__main__ import read_report
        from replay.bundle import dashboard_input
        self.report(["untrusted.wav"])
        payload = dashboard_input(read_report(self.run))
        self.assertNotIn("iteration_count", json.loads(payload)["metrics"])
        self.assertNotIn("private-trace", payload)
        self.assertNotIn("untrusted.wav", payload)
        self.assertNotIn("</script>", payload)
        self.assertEqual(json.loads(payload)["status"], "timeout")
        self.assertIn("</script>", json.loads(payload)["transcript"]["turns"][0]["text"])

    def test_bundle_effort_counts_and_redacted_task_support(self):
        from replay.__main__ import read_report
        from replay.bundle import dashboard_input
        from replay.__main__ import has_task_evidence
        self.report([None, None])
        report = read_report(self.run)
        report.transcript.turns[0].state = "sent"
        report.metrics.iteration_count = 1
        report.metrics.misunderstood_phrase_count = 0
        data = json.loads(dashboard_input(report))
        self.assertEqual(data["metrics"]["iteration_count"], 1)
        self.assertEqual(data["metrics"]["misunderstood_phrase_count"], 0)
        self.assertEqual(data["transcript"]["turns"][0]["state"], "sent")
        cited = report.transcript.turns[1]
        report.metrics.task_completion_turn_ids = [cited.id]
        report.metrics.task_completion_evidence = [" [redacted] [REDACTED] "]
        self.assertFalse(has_task_evidence(report))
        report.metrics.task_completion_evidence = ["Termin [redacted]"]
        self.assertTrue(has_task_evidence(report))
        cited.text = "[redacted]"
        self.assertFalse(has_task_evidence(report))

    def test_completion_requires_receptionist_citations(self):
        self.report([None, None])
        path = self.run / "evaluation.json"
        report = json.loads(path.read_text())
        caller, bot = report["transcript"]["turns"]
        caller["id"], bot["id"] = "caller", "bot"
        report.update(status="completed", metrics={
            "task_completion_status": "completed", "task_completion_evidence": [caller["text"]]
        })
        for ids in (["caller"], ["caller", "bot"], ["bot"]):
            report["metrics"]["task_completion_turn_ids"] = ids
            path.write_text(json.dumps(report))
            self.assertEqual(timeline(self.run)["outcome"], "completed" if ids == ["bot"] else None)
