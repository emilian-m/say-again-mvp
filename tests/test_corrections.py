"""Offline appointment correction tests with synthetic speech and no sockets."""
import base64
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sayagain.caller_policy import followup_policy
from sayagain.corrections import CorrectionTracker
from sayagain.models import CallerBehaviors, EvalReport, SynthesizedUtterance, TurnEvent
from sayagain.scenario import load_scenario

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"
TARGET = "I meant January 19, 2027 at 3:00 PM."
WRONG = "Your appointment is confirmed for January 9, 2027 at 3:00 PM."
RIGHT = "Your appointment is confirmed for January 19, 2027 at 3:00 PM."
TIME = "Your appointment is confirmed for January 19, 2027 at 4:00 PM."


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        self.tracker = CorrectionTracker(self.scenario)
        self.index = 0

    def exchange(self, reply, phrase=TARGET):
        self.index += 2
        return self.tracker.observe(
            TurnEvent(id=f"t{self.index-1:03}", speaker="caller", text=phrase,
                      state="sent", timestamp_ms=0),
            TurnEvent(id=f"t{self.index:03}", speaker="bot", text=reply, timestamp_ms=1),
        )

    def test_limit_is_positive_and_strict(self):
        for value in (0, -1, True, 1.5, "2"):
            with self.assertRaises(ValueError):
                CallerBehaviors(max_failed_corrections=value)

    def test_recovery_on_last_attempt_and_separate_episodes(self):
        for reply in [WRONG, WRONG, WRONG, RIGHT, WRONG, WRONG, WRONG, RIGHT]:
            self.assertFalse(self.exchange(reply))
        evidence = self.tracker.evidence
        self.assertEqual(evidence.registry_counts, {"EFFORT-005": 6, "EFFORT-006": 2})
        self.assertEqual(evidence.attempts[-1].contradicted_again, [])
        self.assertEqual(evidence.stop_slots, [])

    def test_switch_slots_or_omit_facts_breaks_streak(self):
        for reply in (WRONG, WRONG, WRONG, TIME, TIME, TIME, "Let me check.", TIME):
            self.assertFalse(self.exchange(reply))
        self.assertFalse(self.exchange(TIME, "Thanks."))
        self.assertFalse(self.exchange(TIME))
        self.assertFalse(self.exchange(TIME))
        self.assertTrue(self.exchange(TIME))
        self.assertEqual(self.tracker.evidence.stop_slots, ["time"])

    def test_both_slots_one_correction_and_one_loop(self):
        wrong = WRONG.replace("3:00", "4:00")
        self.assertFalse(self.exchange(wrong, "9:30 AM, sorry, January 19, 2027 at 3 PM."))
        self.assertFalse(self.exchange(wrong))
        self.assertFalse(self.exchange(wrong))
        self.assertTrue(self.exchange(wrong))
        self.assertEqual(self.tracker.evidence.registry_counts, {"EFFORT-005": 3, "EFFORT-006": 1})
        self.assertEqual(self.tracker.evidence.stop_slots, ["date", "time"])


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    async def simulate(self, scenario, replies, judge_error=None):
        from sayagain import runner

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        connection = MagicMock()
        ws = connection.__aenter__.return_value
        ws.recv.side_effect = [
            json.dumps(dict(type="audio.output", codec="opus", response=reply,
                            audio_bytes=base64.b64encode(b"OggSOpusHead").decode()))
            for reply in replies
        ]

        async def caller(current, transcript):
            if not transcript.turns:
                return current.caller.goal
            schema, policy = followup_policy(current, transcript)
            if policy["action"] == "confirmed_goal":
                return None
            self.assertEqual(policy["action"], "correct_explicit_mismatch")
            return schema["properties"]["utterance"]["enum"][0]

        async def synthesize(current, script):
            return [SynthesizedUtterance(text=script.utterances[0], media_type="audio/wav",
                                         sample_rate_hz=16000, audio=b"caller audio")]

        judge = AsyncMock(side_effect=judge_error, return_value=SimpleNamespace(
            task_completion_status="completed", task_completion_turn_ids=[f"t{2*len(replies):03}"],
            misunderstood_turn_ids=[]))
        with (patch.object(runner, "load_scenario", return_value=scenario),
              patch.object(runner, "version", return_value="offline"),
              patch.object(runner, "connect", return_value=connection),
              patch.object(runner, "OllamaCallerAgent", return_value=SimpleNamespace(next_utterance=caller)),
              patch.object(runner, "OllamaJudgeAgent", return_value=SimpleNamespace(evaluate=judge)),
              patch.object(runner, "PiperSpeechSynthesizer", return_value=SimpleNamespace(synthesize=synthesize)),
              patch.object(runner, "wav_to_opus", AsyncMock(return_value=b"opus")),
              patch.object(runner, "opus_to_wav", AsyncMock(return_value=b"bot audio"))):
            try:
                report = await runner.run_scenario("fixture", "unused", output_dir=temp.name)
            except runner.RunFailure as error:
                if not judge_error:
                    raise
                report = error.report
        judge.assert_awaited_once_with(scenario, report.transcript)
        self.assertTrue(connection.__aexit__.await_count)
        self.assertEqual(ws.send.await_count, len(replies))
        directory = Path(report.run_directory)
        saved = EvalReport.model_validate_json((directory / "evaluation.json").read_bytes())
        self.assertEqual(saved, report)
        self.assertEqual(len(saved.transcript.turns), 2 * len(replies))
        for turn in saved.transcript.turns:
            self.assertEqual((directory / turn.audio_file).read_bytes(), f"{turn.speaker} audio".encode())
        return saved

    async def test_fifth_exchange_can_complete_task_and_retain_evidence(self):
        scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        self.assertEqual(scenario.caller.behaviors.max_turns, 5)
        report = await self.simulate(scenario, [WRONG, WRONG, TIME, TIME, RIGHT])
        self.assertEqual(report.termination_reason, "exchange_limit")
        self.assertEqual(report.status, "completed")
        self.assertEqual(report.metrics.iteration_count, 5)
        self.assertEqual(report.metrics.task_completion_status, "completed")
        self.assertEqual(report.metrics.task_completion_turn_ids, ["t010"])
        self.assertEqual(report.metrics.task_completion_evidence, [RIGHT])

    async def test_custom_exchange_limit_without_confirmation(self):
        scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        scenario.caller.behaviors = CallerBehaviors(max_turns=1)
        report = await self.simulate(scenario, ["Let me check."])
        self.assertEqual(report.termination_reason, "exchange_limit")
        self.assertEqual(report.metrics.task_completion_status, "partial")

    async def test_correction_loop_takes_precedence_on_last_exchange(self):
        scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        scenario.caller.behaviors.max_turns = 4
        report = await self.simulate(scenario, [WRONG] * 4)
        self.assertEqual(report.termination_reason, "correction_loop")

    async def test_three_failed_date_corrections_still_judged(self):
        report = await self.simulate(load_scenario(SCENARIOS / "en_demo_direct.yaml"), [WRONG] * 4)
        self.assertEqual((report.status, report.termination_reason), ("completed", "correction_loop"))
        self.assertIsNone(report.error)
        metrics = report.metrics
        self.assertEqual(metrics.llm_task_completion_status, "completed")
        self.assertEqual(metrics.task_completion_status, "failed")
        self.assertEqual(metrics.iteration_count, 4)
        self.assertEqual(metrics.misunderstood_phrase_count, 0)
        evidence = metrics.appointment_corrections
        self.assertEqual(evidence.stop_slots, ["date"])
        self.assertEqual([(a.caller_turn_id, a.reply_turn_id) for a in evidence.attempts],
                         [("t003", "t004"), ("t005", "t006"), ("t007", "t008")])

    async def test_german_time_with_custom_limit(self):
        scenario = load_scenario(SCENARIOS / "de_clear_formal.yaml")
        scenario.caller.behaviors.max_failed_corrections = 2
        report = await self.simulate(scenario, ["Der Termin am 15. Januar 2027 um 14:00 Uhr ist bestätigt."] * 3)
        self.assertEqual(report.termination_reason, "correction_loop")
        self.assertEqual(report.metrics.appointment_corrections.stop_slots, ["time"])
        self.assertEqual(report.metrics.task_completion_status, "failed")

    async def test_recovery_before_cutoff(self):
        scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        right = RIGHT.replace("appointment", "appointment with Dr. Bell")
        report = await self.simulate(scenario, [WRONG, WRONG, WRONG, right])
        self.assertEqual(report.termination_reason, "caller_done")
        self.assertEqual(report.metrics.task_completion_status, "completed")

    async def test_judge_failure_preserves_evidence_without_business_verdict(self):
        scenario = load_scenario(SCENARIOS / "en_demo_direct.yaml")
        report = await self.simulate(scenario, [WRONG] * 4, RuntimeError("judge unavailable"))
        self.assertEqual(report.status, "evaluation_error")
        self.assertEqual(report.termination_reason, "correction_loop")
        self.assertIsNone(report.metrics.task_completion_status)
        self.assertEqual(len(report.metrics.appointment_corrections.attempts), 3)
