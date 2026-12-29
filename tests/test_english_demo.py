import unittest
from pathlib import Path
from types import SimpleNamespace

from sayagain.appointments import caller_fidelity, slot_check
from sayagain.caller_policy import followup_policy
from sayagain.models import CallTranscript, TurnEvent
from sayagain.scenario import load_scenario

SCENARIOS = Path(__file__).parents[1] / "scenarios"


class EnglishDemoTests(unittest.TestCase):
    def test_demo_contract(self):
        for case, surname in [
            ("direct", "Bell"),
            ("surname", "Szczepanski"),
            ("correction", "Bell"),
        ]:
            with self.subTest(case=case, surname=surname):
                name = f"en_demo_{case}"
                scenario = load_scenario(SCENARIOS / f"{name}.yaml")
                assert scenario.name == name and scenario.locale == "en-US"
                appointment = scenario.appointment
                assert appointment.doctor == f"Dr. {surname}"
                assert appointment.original_date.isoformat() == "2027-01-15"
                assert appointment.original_time.strftime("%H:%M") == "09:30"
                assert appointment.requested_date.isoformat() == "2027-01-19"
                assert appointment.requested_time.strftime("%H:%M") == "15:00"
                goal = scenario.caller.goal
                assert f"Dr. {surname} on January 15, 2027 at 9:30 AM" in goal
                assert goal.endswith("January 19, 2027 at 3:00 PM.")
                assert ("January 19, 2027 at 9:30 AM" in goal) == (case == "correction")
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
                text = f"Your appointment with Dr. {surname} is confirmed for January 19, 2027 at {time}."
                history = CallTranscript(turns=[TurnEvent(id="t001", speaker="bot", text=text, timestamp_ms=1)])
                assert slot_check(scenario, history, [])["status"] != "matched"
                assert followup_policy(scenario, history)[1]["action"] == action
