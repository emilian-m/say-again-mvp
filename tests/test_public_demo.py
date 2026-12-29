"""Offline smoke tests using only synthetic reports and short local WAVs."""
import html
import json
import re
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from replay.bundle import ROOT, bundle
from replay.public_demo import CARDS, generate


class PublicDemoTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name)
        self.output = self.source / "site"
        # Clean checkouts need no Node installation. Exercise the real build when present.
        if not (ROOT / ".artifacts/offline/dashboard.js").exists():
            build = self.source / ".artifacts/offline"
            build.mkdir(parents=True)
            for name in ("dashboard.js", "dashboard.css", "third-party-licenses.txt"):
                (build / name).write_text("/* fixture */")
            (self.source / "assets").symlink_to(ROOT / "assets", target_is_directory=True)
            self.enterContext(patch("replay.bundle.ROOT", self.source))
        for index, (name, _, _) in enumerate(CARDS):
            directory = self.source / name
            directory.mkdir()
            scripted = index == 3
            configuration = {"scripted_demo": True, "locale": "en-US"} if scripted else {}
            turns = []
            for number, role in enumerate(("caller", "sut"), 1):
                filename = f"turn{int(scripted):02}_{role}.wav"
                with wave.open(str(directory / filename), "wb") as clip:
                    clip.setparams((1, 2, 16000, 0, "NONE", ""))
                    clip.writeframes(b"\0\0" * 800)
                turns.append(dict(id=f"t{number:03}", timestamp_ms=number * 50,
                                  speaker="caller" if number == 1 else "bot",
                                  audio_file=filename, text=f"Fixture {index} {role} </script>"))
            report = dict(schema_version=2, scenario_name=name, run_id=f"fixture-{index}",
                          run_directory=".", configuration=configuration, status="completed",
                          stage="finished", started_at="2027-01-01T00:00:00Z",
                          caller_prompt_version="1", judge_prompt_version="1",
                          transcript={"turns": turns})
            (directory / "evaluation.json").write_text(json.dumps(report))

    def test_pages_embed_only_their_own_replay_and_dashboard(self):
        generate(self.source, self.output)
        index = (self.output / "index.html").read_text()
        links = re.findall(r'<a data-page href="([^"]+)"', index)
        self.assertEqual(links, [name + ".html" for name, _, _ in CARDS])
        self.assertEqual(index.count("Measured run"), 3)
        self.assertEqual(index.count("Scripted · Simulated results"), 1)
        self.assertIn("localStorage.theme", index)
        self.assertNotIn("Fixture ", index)
        for i, link in enumerate(links):
            page = (self.output / link).read_text()
            self.assertIn('href="index.html"', page)
            self.assertIn('id="root"', page)
            self.assertIn('id="replay"', page)
            self.assertIn('Third-party licenses', page)
            self.assertNotRegex(page, r'(?:src|href)="(?:/|https?:)')
            player = html.unescape(page.split('srcdoc="', 1)[1].split('"', 1)[0])
            data = json.loads(player.split('id="data">')[1].split("</script>")[0])
            self.assertEqual(data["title"], CARDS[i][0])
            self.assertEqual(data["demo"], i == 3)
            self.assertTrue(all(turn["audio"] for turn in data["turns"]))
            payload = page.split('id="evaluation"', 1)[1].split(">", 1)[1].split("</script>", 1)[0]
            dashboard = json.loads(payload)
            self.assertEqual(dashboard["run_id"], f"fixture-{i}")
            self.assertEqual(dashboard["transcript"]["turns"][0]["text"], data["turns"][0]["text"])
        self.assertNotIn("All conversations", bundle(self.source / CARDS[0][0]))
        with self.assertRaises(FileExistsError):
            generate(self.source, self.output)

    def test_invalid_export_never_publishes_partial_site(self):
        path = self.source / CARDS[1][0] / "evaluation.json"
        original = json.loads(path.read_text())
        for change in ({"scenario_name": CARDS[0][0]}, {"configuration": {"private": True}},
                       {"transcript": {"turns": []}}):
            with self.subTest(change=change):
                path.write_text(json.dumps(original | change))
                with self.assertRaises(ValueError):
                    generate(self.source, self.output)
                self.assertFalse(self.output.exists())

    def test_duplicate_run_ids_rejected_even_when_scenarios_differ(self):
        path = self.source / CARDS[1][0] / "evaluation.json"
        report = json.loads(path.read_text())
        for run_id in ("fixture-0", " fixture-0 ", " "):
            with self.subTest(run_id=run_id):
                path.write_text(json.dumps(report | {"run_id": run_id}))
                with self.assertRaisesRegex(ValueError, "run ID"):
                    generate(self.source, self.output)
                self.assertFalse(self.output.exists())

    def raw_inputs(self):
        raw = self.source / "raw"
        for index, (name, _, _) in enumerate(CARDS):
            run_id = f"20270101T120000Z-{index:010x}"
            run = raw / name / run_id
            run.mkdir(parents=True)
            fixture = self.source / CARDS[0][0]
            report = json.loads((fixture / "evaluation.json").read_text())
            report.update(run_id=run_id, scenario_name=name, run_directory="/private-path",
                          configuration={"hidden": "private-config"},
                          metrics={"task_completion_evidence": ["user@example.org"]})
            for turn in report["transcript"]["turns"]:
                turn["text"] = f"Offline call {index} {turn['speaker']}"
                filename = turn["audio_file"]
                (run / filename).write_bytes((fixture / filename).read_bytes())
            (run / "evaluation.json").write_text(json.dumps(report))
        return raw

    def test_public_sanitization_is_separate_from_ci(self):
        from ci.export import export

        raw = self.raw_inputs()
        for name, _, _ in CARDS:
            with self.assertRaisesRegex(ValueError, "Unexpected scenario"):
                export(raw / name, self.source)
        generate(raw, self.output, from_raw=True)
        self.assertEqual(len(list(self.output.iterdir())), 5)
        for i, (name, _, _) in enumerate(CARDS):
            page = (self.output / f"{name}.html").read_text()
            self.assertIn(f"Offline call {i} caller", page)
            self.assertIn("[redacted]", page)
            for private in ("user@example.org", "private-config", "private-path"):
                self.assertNotIn(private, page)

    def test_raw_duplicate_run_is_not_published(self):
        raw = self.raw_inputs()
        first, second = (next((raw / card[0]).iterdir()) for card in CARDS[:2])
        path = second / "evaluation.json"
        report = json.loads(path.read_text())
        path.write_text(json.dumps(report | {"run_id": first.name}))
        second.rename(second.with_name(first.name))
        with self.assertRaisesRegex(ValueError, "duplicate run ID"):
            generate(raw, self.output, from_raw=True)
        self.assertFalse(self.output.exists())

    def test_raw_export_fails_closed(self):
        raw = self.raw_inputs()
        path = next((raw / CARDS[0][0]).glob("*/evaluation.json"))
        original = json.loads(path.read_text())
        for change in ({"scenario_name": CARDS[1][0]}, {"scenario_name": None},
                       {"scenario_name": "en_clear_formal_reschedule"},
                       {"configuration": {"scripted_demo": True}}, {"stage": "unsafe"},
                       {"status": "timeout"}):
            with self.subTest(change=change):
                path.write_text(json.dumps(original | change))
                with self.assertRaises(ValueError):
                    generate(raw, self.output, from_raw=True)
                self.assertFalse(self.output.exists())
        original["transcript"]["turns"][0]["text"] = "user@example.org"
        path.write_text(json.dumps(original))
        with self.assertRaisesRegex(ValueError, "Incomplete or unsafe"):
            generate(raw, self.output, from_raw=True)
        self.assertFalse(self.output.exists())
