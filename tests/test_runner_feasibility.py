"""Offline checks with fabricated data only. No Docker or workflow execution."""
import base64
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

import yaml

from ci import measure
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

    def test_manual_job_contract(self):
        path = Path(".github/workflows/runner-feasibility.yml")
        spec = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(list(spec["on"]), ["workflow_dispatch"])
        options = spec["on"]["workflow_dispatch"]["inputs"]["profile"]["options"]
        self.assertEqual(set(options), set(PROFILES))
        self.assertEqual(spec["on"]["workflow_dispatch"]["inputs"]["profile"]["default"], "lightweight")
        export_step, replay, upload = spec["jobs"]["measure"]["steps"][-3:]
        self.assertIn("/export.py", export_step["run"])
        self.assertIn("always()", replay["if"])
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
        self.assertEqual(limits["measurement_step"], int(job["steps"][2]["timeout-minutes"]) * 60)
        self.assertEqual(job["runs-on"], "ubuntu-latest")
        self.assertEqual(job["steps"][-1]["with"]["path"], "${{ runner.temp }}/feasibility/")
        self.assertEqual(job["steps"][2]["env"]["HOSTED_RUNNER_CONTEXT"], "${{ runner.environment }}")
        self.assertEqual([name for name, _ in STEPS], [
            "sdk_cleanup", "build_sut", "build_evaluator", "buildkit_cleanup",
            "ollama_image", "ollama_model", "sut_startup", "prepare", "evaluate"])
        step = job["steps"][2]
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
        self.assertIn("scenarios/de_clear_formal.yaml", STEPS[-1][1])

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
            env = dict(PROFILE="reference", RUNNER_TEMP=d, OUTPUT_DIR=str(Path(d)/"raw"),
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
