"""Offline checks with fabricated data only. No Docker or workflow execution."""
import base64
import html
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import wave

import yaml

from ci import build_dashboard, measure
from ci.export import export
from ci.generate_replay import generate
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
                     "task_completion_evidence": ["Guten Tag"],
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

    def replay_data(self):
        generate(self.out)
        html = (self.out / "replay.html").read_text(encoding="utf-8")
        self.assertNotIn("private", html)
        self.assertNotIn("__REPORT__", html)
        payload = html.split('<script type="application/json" id="data">', 1)[1]
        data = json.loads(payload.split("</script>", 1)[0])
        self.assertTrue(data["synthetic"])
        self.assertFalse(data["demo"])
        return data

    def test_loop_export_preserves_correction_references_and_rejects_bad_pairs(self):
        self.report["termination_reason"] = "correction_loop"
        attempt = dict(caller_turn_id="t003", reply_turn_id="t004", corrected_slots=["date"],
                       contradicted_again=["date"])
        self.report["metrics"]["appointment_corrections"] = dict(
            limit=1, attempts=[attempt], stop_slots=["date"],
            registry_counts={"EFFORT-005": 1, "EFFORT-006": 0})
        self.clips()
        for turn in self.report["transcript"]["turns"].copy():
            audio = turn["audio_file"]
            name = audio.replace("00", "01")
            (self.run / name).write_bytes((self.run / audio).read_bytes())
            self.report["transcript"]["turns"].append(turn | {"audio_file": name})
        self.save()
        self.assertTrue(export(self.raw, self.out))
        saved = EvalReport.model_validate_json((self.out / "evaluation.json").read_bytes())
        self.assertEqual(saved.termination_reason, "correction_loop")
        self.assertEqual(saved.metrics.appointment_corrections.attempts[0].reply_turn_id, "t004")
        attempt["reply_turn_id"] = "t002"
        self.save()
        with self.assertRaisesRegex(ValueError, "Invalid correction evidence"):
            export(self.raw, self.out)

    def test_caller_error_export_keeps_only_allowlisted_code(self):
        self.report.update(status="caller_error", stage="caller", error="private details",
                           error_code="caller_validation_exhausted", metrics={})
        self.save()
        self.assertFalse(export(self.raw, self.out))
        content = (self.out / "evaluation.json").read_text()
        self.assertNotIn("private", content)
        self.assertIsNone(json.loads(content)["error"])
        self.assertEqual(json.loads(content)["error_code"], "caller_validation_exhausted")

    def test_arbitrary_diagnostic_text_is_rejected(self):
        self.report.update(status="caller_error", stage="caller", error_code="private details")
        self.save()
        with self.assertRaises(ValueError):
            export(self.raw, self.out)
        self.assertFalse((self.out / "evaluation.json").exists())

    def test_replay_embeds_exported_wavs_and_outcome(self):
        self.clips()
        self.save()
        self.assertTrue(export(self.raw, self.out))
        data = self.replay_data()
        self.assertEqual((data["status"], data["outcome"]), ("completed", "failed"))
        self.assertEqual([turn["timestamp_ms"] for turn in data["turns"]], [0, 5])
        for turn, name in zip(data["turns"], ("turn00_caller.wav", "turn00_sut.wav")):
            self.assertEqual(base64.b64decode(turn["audio"]), (self.out / name).read_bytes())
        with self.assertRaises(FileExistsError):
            generate(self.out)

    def test_replay_interrupted_with_redacted_audio(self):
        self.clips()
        self.report.update(status="interrupted", metrics={})
        self.report["transcript"]["turns"][0]["text"] = "Hallo https://private"
        self.save()
        self.assertFalse(export(self.raw, self.out))
        data = self.replay_data()
        self.assertEqual(data["status"], "interrupted")
        self.assertIsNone(data["outcome"])
        caller, bot = data["turns"]
        self.assertEqual(caller["text"], "Hallo [redacted]")
        self.assertNotIn("audio", caller)
        self.assertIn("audio", bot)

    def test_replay_without_checkpoint_or_turns(self):
        generate(self.out)
        self.assertFalse((self.out / "replay.html").exists())
        self.report.update(status="running", metrics={}, transcript={"turns": []})
        self.save()
        self.assertFalse(export(self.raw, self.out))
        self.assertEqual(self.replay_data()["turns"], [])

    def test_replay_reserve_preserves_diagnostics(self):
        self.save()
        self.assertFalse(export(self.raw, self.out))
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        with patch("ci.generate_replay.shutil.disk_usage") as disk:
            disk.return_value.free = measure.RESERVE
            with self.assertRaisesRegex(SystemExit, "disk reserve"):
                generate(self.out)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.out.iterdir()})
        self.assertTrue(all("audio" not in t for t in self.replay_data()["turns"]))

    def dashboard_fixture(self):
        # Exercise the actual packager without requiring npm in the Python suite.
        root = self.out.parent
        build = root / ".artifacts/offline"
        build.mkdir(parents=True)
        (build / "dashboard.js").write_text('const logo = "/say-again-logo.png";')
        (build / "dashboard.css").write_text("body{color:navy}")
        (build / "third-party-licenses.txt").write_text("MIT & BSD </pre><script>unsafe()</script>")
        branding = root / "assets/branding"
        branding.mkdir(parents=True)
        for name in ("say-again-logo.png", "say-again-character.png"):
            (branding / name).write_bytes(b"fixture")
        return root

    def test_both_html_verdicts_require_completed_execution_and_visible_support(self):
        root = self.dashboard_fixture()
        for index, (status, evidence, expected) in enumerate([
            ("completed", "Guten Tag", "failed"),
            ("completed", "https://private", None),
            ("completed", "", None),
            ("interrupted", "Guten Tag", None),
        ]):
            with self.subTest(status=status, evidence=evidence):
                self.report["status"] = status
                self.report["metrics"]["task_completion_evidence"] = [evidence]
                self.save()
                directory = root / str(index)
                directory.mkdir()
                export(self.raw, directory)
                generate(directory)
                with patch("replay.bundle.ROOT", root):
                    generate(directory, demo=True)
                standalone = (directory / "replay.html").read_text()
                page = (directory / "say-again-demo.html").read_text()
                embedded = html.unescape(page.split('srcdoc="', 1)[1].split('"></iframe>', 1)[0])
                for player in (standalone, embedded):
                    self.assertIn('id="theme"', player)
                    self.assertIn(':root.dark', player)
                    self.assertNotIn('THEME_CSS', player)
                    self.assertLess(player.index("localStorage.theme"), player.index("<style>"))
                    data = json.loads(player.split('id="data">', 1)[1].split("</script>", 1)[0])
                    self.assertEqual(data["outcome"], expected)

    def test_demo_after_export_keeps_replay_and_only_approved_speech(self):
        self.clips()
        self.report["transcript"]["turns"][0]["text"] = "Hallo https://private"
        self.report.update(status="interrupted", metrics={})
        self.save()
        self.assertFalse(export(self.raw, self.out))
        generate(self.out)
        replay = (self.out / "replay.html").read_bytes()
        root = self.dashboard_fixture()
        with patch("replay.bundle.ROOT", root):
            generate(self.out, demo=True)
            with self.assertRaises(FileExistsError):
                generate(self.out, demo=True)
        self.assertEqual((self.out / "replay.html").read_bytes(), replay)
        page = (self.out / "say-again-demo.html").read_text(encoding="utf-8")
        self.assertNotIn("private", page)
        self.assertIn("data:image/png;base64,", page)
        self.assertIn("body{color:navy}", page)
        self.assertIn("Third-party licenses", page)
        self.assertIn("MIT &amp; BSD &lt;/pre&gt;", page)
        self.assertNotIn("<script>unsafe()", page)
        self.assertIn('id="evaluation" data-scripted="false"', page)
        player = html.unescape(page.split('srcdoc="', 1)[1].split('"></iframe>', 1)[0])
        data = json.loads(player.split('id="data">', 1)[1].split("</script>", 1)[0])
        self.assertTrue(data["bundle"])
        self.assertEqual(data["status"], "interrupted")
        caller, bot = data["turns"]
        self.assertNotIn("audio", caller)
        self.assertEqual(base64.b64decode(bot["audio"]), (self.out / "turn00_sut.wav").read_bytes())

    def test_demo_missing_checkpoint_build_failure_and_reserve(self):
        generate(self.out, demo=True)
        self.assertFalse((self.out / "say-again-demo.html").exists())
        self.save()
        export(self.raw, self.out)
        generate(self.out)
        (self.out / "summary.json").write_text("{}")
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        with patch("replay.bundle.ROOT", self.out.parent), self.assertRaises(FileNotFoundError):
            generate(self.out, demo=True)
        with (patch("ci.generate_replay.bundle", return_value="demo"),
              patch("ci.generate_replay.shutil.disk_usage") as disk):
            disk.return_value.free = measure.RESERVE + 3
            with self.assertRaisesRegex(SystemExit, "disk reserve"):
                generate(self.out, demo=True)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.out.iterdir()})

    def test_exchange_limit_and_legacy_turn_limit_are_exportable(self):
        self.clips()
        for reason in ("exchange_limit", "turn_limit"):
            self.report["termination_reason"] = reason
            self.save()
            self.assertTrue(export(self.raw, self.out))
            data = json.loads((self.out / "evaluation.json").read_text())
            self.assertEqual(data["termination_reason"], reason)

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
                env = dict(FEASIBILITY_STARTED=str(int(measure.time.time())),
                           PROFILE="reference", RUNNER_TEMP=d, OUTPUT_DIR=str(Path(d)/"raw"),
                           EVALUATOR_REVISION="test", SUT_REVISION="test", CALL_TIMEOUT_SECONDS="450")
                with (patch.object(measure.os, "environ", env),
                      patch.object(measure, "require_hosted_runner"),
                      patch.object(measure, "STEPS", [STEPS[1], STEPS[2]]),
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

    def test_dashboard_container_allowlist(self):
        args = build_dashboard.command("local", self.out, "/runtime/node", "/runtime/npm")
        mounts = [args[i+1] for i, arg in enumerate(args) if arg == "-v"]
        self.assertEqual([m for m in mounts if m.endswith(":rw")], [
            f"{self.out.absolute() / name}:/output/{name}:rw" for name in build_dashboard.ASSETS])
        self.assertEqual([args[i+1] for i, arg in enumerate(args) if arg == "-e"],
                         ["HOME=/tmp", "PATH=/runtime:/bin:/usr/bin"])
        self.assertEqual({m.split(":")[1] for m in mounts if m.endswith(":ro")},
                         {"/bin", "/lib", "/lib64", "/usr/bin", "/usr/lib", "/runtime/node", "/npm",
                          "/input/package.json", "/input/package-lock.json", "/input/tsconfig.json",
                          "/input/vite.offline.ts", "/input/src"})
        for token in ("--read-only", "--tmpfs", "/tmp:exec,size=512m,mode=1777", "--ulimit",
                      "--cap-drop", "no-new-privileges"):
            self.assertIn(token, args)
        for token in ("--ignore-scripts", "--no-audit", "vite build --config vite.offline.ts"):
            self.assertIn(token, args[-1])
        subprocess.run(["bash", "-n"], input=args[-1], text=True, check=True)

    def test_dashboard_reserve_interrupts_running_container(self):
        cidfile = self.out / "cid"
        cidfile.write_text("test-container")
        with (patch.object(build_dashboard.shutil, "disk_usage") as disk,
              patch.object(build_dashboard.subprocess, "Popen") as launch,
              patch.object(build_dashboard.subprocess, "run") as remove,
              patch.object(build_dashboard.time, "sleep")):
            disk.side_effect = [SimpleNamespace(free=2 * measure.RESERVE), SimpleNamespace(free=measure.RESERVE)]
            proc = launch.return_value.__enter__.return_value
            proc.poll.return_value = None
            with self.assertRaisesRegex(SystemExit, "reserve"):
                build_dashboard.run_build(["docker", "run"], cidfile)
            proc.kill.assert_called_once()
            remove.assert_called_once_with(["docker", "rm", "-f", "test-container"], check=False)

    def test_recovery_window_includes_setup_time(self):
        with patch.dict(measure.os.environ, FEASIBILITY_STARTED="1000"):
            for now, expected in [(1000, 900), (1150, 750), (1899.9, 0), (2000, 0)]:
                with patch.object(measure.time, "time", return_value=now):
                    self.assertEqual(measure.measurement_budget(), expected)

    def test_sut_voice_override_is_one_optional_argument(self):
        sut = yaml.safe_load(Path("docker-compose.yml").read_text())["services"]["sut"]
        self.assertEqual(sut["environment"]["SUT_PIPER_VOICE"], "${SUT_PIPER_VOICE:-}")
        # Resolve Compose dollar escapes and capture argv without starting the SUT.
        shell, flag, script, name = sut["entrypoint"]
        script = script.replace("$$", "$").replace("exec sayagain-ws-sut", "printf '%s\\n'")
        for voice in ("", "/voices/custom voice; test.onnx"):
            with self.subTest(voice=voice):
                result = subprocess.run(
                    [shell, flag, script, name, "--locale", "de-DE"],
                    env={"SUT_PIPER_VOICE": voice}, capture_output=True, text=True, check=True,
                )
                extra = ["--piper-voice", voice] if voice else []
                self.assertEqual(result.stdout.splitlines(), ["--locale", "de-DE", *extra])

    def test_manual_job_contract(self):
        path = Path(".github/workflows/runner-feasibility.yml")
        spec = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(list(spec["on"]), ["workflow_dispatch"])
        options = spec["on"]["workflow_dispatch"]["inputs"]["profile"]["options"]
        self.assertEqual(set(options), set(PROFILES))
        self.assertEqual(spec["on"]["workflow_dispatch"]["inputs"]["profile"]["default"], "lightweight")
        export_step, replay, demo, upload = spec["jobs"]["measure"]["steps"][-4:]
        self.assertIn("/export.py", export_step["run"])
        self.assertIn("always()", replay["if"])
        self.assertIn("always()", demo["if"])
        self.assertIn("runner.environment == 'github-hosted'", demo["if"])
        self.assertEqual(demo["timeout-minutes"], "1")
        script = demo["run"]
        steps = spec["jobs"]["measure"]["steps"]
        clock, checkout, build, sut, measurement, shutdown = steps[:6]
        self.assertIn("FEASIBILITY_STARTED", clock["run"])
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertIn("ci.build_dashboard", build["run"])
        self.assertEqual(build["continue-on-error"], "true")
        self.assertNotIn("secrets.", str(build))
        self.assertIn("SUT_READ_TOKEN", str(sut))
        env = spec["jobs"]["measure"]["env"]
        self.assertRegex(env["SUT_REVISION"], r"^[0-9a-f]{40}$")
        self.assertEqual(sut["with"]["ref"], "${{ env.SUT_REVISION }}")
        self.assertEqual(env["DEMO_LOCALE"], "${{ inputs.locale }}")
        services = yaml.safe_load(Path("docker-compose.yml").read_text())["services"]
        sut_build = services["sut"]["build"]["args"]
        self.assertEqual(sut_build["SOURCE_REVISION"], "${SUT_REVISION:-unknown}")
        locale = "${DEMO_LOCALE:-en-US}"
        self.assertEqual(sut_build["SUT_LOCALE"], locale)
        command = services["sut"]["command"]
        self.assertEqual(command[command.index("--locale") + 1], locale)
        self.assertNotIn("--piper-voice", command)
        self.assertEqual(services["evaluator"]["build"]["args"]["DEMO_LOCALE"], locale)
        self.assertEqual(services["evaluator"]["environment"]["DEMO_LOCALE"], locale)
        self.assertEqual(demo["env"]["DASHBOARD_OUTCOME"], "${{ steps.dashboard.outcome }}")
        self.assertIn("feasibility/evaluation.json", script)
        self.assertNotIn("npm", script)
        for step, seconds in zip((shutdown, export_step, replay, demo), (20, 25, 25, 30)):
            self.assertIn(f"timeout -k 2s {seconds}s docker", step["run"])
        self.assertEqual(upload["timeout-minutes"], "2")
        self.assertGreater(measure.RECOVERY_SECONDS, 108 + 120)
        for token in ("--network none", "--read-only", "--cap-drop ALL",
                      "--pull never", "--user", "/app/.artifacts/offline:ro",
                      "/app/assets/branding:ro", "feasibility:/export", "-m ci.generate_replay --demo"):
            self.assertIn(token, script)
        self.assertNotIn("/raw", script)
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)
        self.assertIn("always()", upload["if"])
        for token in ("--network none", "--pull never", "feasibility:/export",
                      "/app/replay:ro", "/app/ci:ro", "-m ci.generate_replay"):
            self.assertIn(token, replay["run"])
        self.assertNotIn("/raw", replay["run"])
        subprocess.run(["bash", "-n"], input=replay["run"], text=True, check=True)
        job = spec["jobs"]["measure"]
        self.assertEqual(job["timeout-minutes"], "20")
        with patch.object(measure.os, "environ", {}):
            limits = measure.configure_timeouts()
        self.assertEqual(limits["job"], int(job["timeout-minutes"]) * 60)
        self.assertEqual(limits["measurement_step"], int(measurement["timeout-minutes"]) * 60)
        self.assertEqual(job["runs-on"], "ubuntu-latest")
        self.assertEqual(job["steps"][-1]["with"]["path"], "${{ runner.temp }}/feasibility/")
        self.assertEqual(measurement["env"]["HOSTED_RUNNER_CONTEXT"], "${{ runner.environment }}")
        self.assertEqual([name for name, _ in STEPS], [
            "sdk_cleanup", "build_sut", "build_evaluator", "buildkit_cleanup",
            "ollama_image", "ollama_model", "sut_startup", "prepare", "evaluate"])
        step = measurement
        self.assertEqual(step["if"], "success() && runner.environment == 'github-hosted' && runner.os == 'Linux'")
        shell = step["run"]
        self.assertIn("paths=(/usr/local/lib/android/sdk /usr/share/dotnet /opt/ghc)", shell)
        self.assertIn('observe sdk_cleanup sudo -n rm -rf --one-file-system -- "${paths[@]}"', shell)
        self.assertIn("observe buildkit_cleanup docker --context default builder prune --all --force", shell)
        self.assertIn('realpath -m -- "$path"', shell)
        self.assertIn('mountpoint -q -- "$path"', shell)
        subprocess.run(["bash", "-n"], input=shell, text=True, check=True)
        self.assertIsNone(STEPS[0][1])
        self.assertIsNone(STEPS[3][1])
        for _, command in STEPS:
            if command:
                self.assertEqual(command[:len(measure.COMPOSE)], measure.COMPOSE)
                self.assertNotIn("prune", command)
                self.assertNotIn("rm", command)
        self.assertIn(measure.SCENARIO, STEPS[-1][1])
        locale = spec["on"]["workflow_dispatch"]["inputs"]["locale"]
        self.assertEqual(locale["default"], "en-US")
        self.assertEqual(set(locale["options"]), {"en-US", "de-DE"})

    def test_runner_identity_fails_closed(self):
        hosted = dict(GITHUB_ACTIONS="true", RUNNER_ENVIRONMENT="github-hosted",
                      HOSTED_RUNNER_CONTEXT="github-hosted", RUNNER_OS="Linux")
        for env in [{}, *[dict(hosted, **{key: "self-hosted"}) for key in hosted],
                    dict(hosted, DOCKER_HOST="remote")]:
            with (self.subTest(env=env), patch.object(measure.os, "environ", env),
                  patch.object(measure.subprocess, "Popen") as launch):
                with self.assertRaisesRegex(SystemExit, "Requires"):
                    measure.main()
                launch.assert_not_called()

    def simulate(self, failure=None, stall=None):
        with tempfile.TemporaryDirectory(dir=".") as d:
            env = dict(FEASIBILITY_STARTED=str(int(measure.time.time())),
                       PROFILE="reference", RUNNER_TEMP=d, OUTPUT_DIR=str(Path(d)/"raw"),
                       EVALUATOR_REVISION="test", SUT_REVISION="test")
            clock = 0
            commands = []
            stages = iter(name for name, args in STEPS if args)
            statuses = io.StringIO("".join(f"{int(name == failure)}\n"
                                           for name, args in STEPS if args is None))
            messages = io.StringIO()
            usage = iter([900, 900, 100])

            def sample():
                used = next(usage, 600)
                return (100, 75, 100, used, 2 * measure.RESERVE - used)

            def advance(seconds):
                nonlocal clock
                clock += 480 if commands[-1] == stall else 10

            def start(args, **kwargs):
                name = next(stages)
                commands.append(name)
                proc = launch.return_value
                proc.stdout = io.BytesIO()
                proc.returncode = int(name == failure)
                proc.poll.return_value = None if name == stall else proc.returncode
                return proc

            with (patch.object(measure.os, "environ", env),
                  patch.object(measure, "require_hosted_runner"),
                  patch.object(measure, "snapshot", side_effect=sample),
                  patch.object(measure.time, "sleep", side_effect=advance),
                  patch.object(measure.time, "monotonic", side_effect=lambda: clock),
                  patch.object(measure.sys, "stdin", statuses),
                  patch.object(measure.sys, "stdout", messages),
                  patch.object(measure.select, "select", return_value=([statuses], [], [])),
                  patch.object(measure.os, "killpg") as kill,
                  patch.object(measure.subprocess, "Popen", side_effect=start) as launch):
                if failure or stall:
                    with self.assertRaises(SystemExit):
                        measure.main()
                else:
                    measure.main()
                if stall:
                    kill.assert_called_once_with(launch.return_value.pid, measure.signal.SIGTERM)
                else:
                    kill.assert_not_called()
            summary = json.loads((Path(d)/"feasibility/summary.json").read_text())
            return summary, messages.getvalue().splitlines(), launch.call_args_list

    def test_cleanup_order_and_disk_accounting(self):
        for failure in ("sdk_cleanup", "build_sut", "build_evaluator"):
            with self.subTest(failure=failure):
                summary, messages, _ = self.simulate(failure=failure)
                self.assertEqual(messages, ["sdk_cleanup"])
                self.assertEqual(list(summary["stages"])[-1], failure)
        summary, _, calls = self.simulate(failure="buildkit_cleanup")
        self.assertEqual(list(summary["stages"])[-1], "buildkit_cleanup")
        self.assertEqual(len(calls), 2)
        summary, messages, calls = self.simulate()
        self.assertEqual(messages, ["sdk_cleanup", "buildkit_cleanup"])
        self.assertEqual(list(summary["stages"]), list(dict(STEPS)))
        self.assertEqual(summary["peak_disk_growth_bytes"], 0)
        self.assertEqual(summary["post_cleanup_disk_used_bytes"], 100)
        self.assertEqual(summary["post_cleanup_peak_disk_growth_bytes"], 500)
        sdk = summary["stages"]["sdk_cleanup"]
        self.assertEqual(sdk["disk_delta_bytes"], -800)
        self.assertEqual(sdk["peak_disk_used_bytes"], 900)
        self.assertEqual(sdk["min_disk_free_bytes"], 2 * measure.RESERVE - 900)
        self.assertEqual(calls[3].args[0][-2], "470")
        self.assertEqual(calls[4].args[0][-2], "460")

    def test_shared_startup_deadline(self):
        for stage in ("ollama_image", "ollama_model", "sut_startup"):
            with self.subTest(stage=stage):
                summary, _, _ = self.simulate(stall=stage)
                self.assertEqual(list(summary["stages"])[-1], stage)
                self.assertEqual(summary["stages"][stage]["stopped_by"], "startup_timeout")
