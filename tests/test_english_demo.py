import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from sayagain.appointments import caller_fidelity, slot_check
from sayagain.caller_policy import followup_policy
from sayagain.models import CallTranscript, TurnEvent
from sayagain.scenario import load_scenario

SCENARIOS = Path(__file__).parents[1] / "scenarios"


class EnglishDemoTests(unittest.TestCase):
    def test_demo_contract(self):
        for name, surname, original, target in [
            ("en_demo_direct", "Bell", "January 15, 2027 at 9:30 AM", "January 19"),
            ("en_demo_surname", "Szczepanski", "March 8, 2027 at 10:00 AM", "March 8"),
            ("en_demo_correction", "Bell", "March 8, 2027 at 9:30 AM", "April 6"),
            ("en_train_hesitant_english", "Wagner", "March 8, 2027 at 10:00 AM", "March 8"),
        ]:
            with self.subTest(name=name):
                scenario = load_scenario(SCENARIOS / f"{name}.yaml")
                hesitant = name == "en_train_hesitant_english"
                self.assertEqual(scenario.name, name + "_reschedule" if hesitant else name)
                self.assertEqual(scenario.locale, "en-US")
                profile = scenario.caller.input_profile
                self.assertEqual(profile.language_profile, "hesitant_english" if hesitant else "standard_english")
                self.assertEqual(profile.noise_profile, "heavy_train" if hesitant else "none")
                appointment = scenario.appointment
                self.assertEqual(appointment.doctor, f"Dr. {surname}")
                start = datetime.strptime(original, "%B %d, %Y at %I:%M %p")
                self.assertEqual(appointment.original_date, start.date())
                self.assertEqual(appointment.original_time, start.time())
                self.assertEqual(appointment.requested_date,
                                 datetime.strptime(target + ", 2027", "%B %d, %Y").date())
                self.assertEqual(appointment.requested_time.strftime("%H:%M"), "15:00")
                goal = scenario.caller.goal
                self.assertIn(f"Dr. {surname} on {original}", goal)
                self.assertTrue(goal.endswith(f"{target}, 2027 at 3:00 PM."))
                self.assertEqual("April 6, 2027 at 9:30 AM" in goal, name == "en_demo_correction")
                caller_fidelity(SimpleNamespace(done=False, utterance=goal), scenario, CallTranscript())

    def test_demo_confirmation_evidence(self):
        for case, surname, time, action in [
            ("direct", "Bell", "3:00 PM", "confirmed_goal"),
            ("surname", "Stevens", "3:00 PM", "confirmed_time_or_clarify_doctor"),
            ("surname", "Szczepanski", "3:00 PM", "confirmed_goal"),
            ("correction", "Bell", "9:30 AM", "correct_explicit_mismatch"),
            ("correction", "Bell", "3:00 PM", "confirmed_goal"),
        ]:
            with self.subTest(case=case, surname=surname, time=time):
                scenario = load_scenario(SCENARIOS / f"en_demo_{case}.yaml")
                day = {"direct": "January 19", "surname": "March 8", "correction": "April 6"}[case]
                text = f"Your appointment with Dr. {surname} is confirmed for {day}, 2027 at {time}."
                history = CallTranscript(turns=[TurnEvent(id="t001", speaker="bot", text=text, timestamp_ms=1)])
                assert slot_check(scenario, history, [])["status"] != "matched"
                assert followup_policy(scenario, history)[1]["action"] == action
