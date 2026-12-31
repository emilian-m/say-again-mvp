"""Track consecutive, explicitly contradicted appointment corrections per call."""

from sayagain.appointments import facts, slot_check
from sayagain.models import AppointmentCorrections, CallTranscript, CorrectionAttempt, Scenario, TurnEvent


class CorrectionTracker:
    def __init__(self, scenario: Scenario):
        self.scenario = scenario
        self.evidence = AppointmentCorrections(limit=scenario.caller.behaviors.max_failed_corrections)
        self.previous: set[str] = set()
        self.streaks: dict[str, int] = {}

    def observe(self, caller: TurnEvent, reply: TurnEvent) -> bool:
        # Only the current response can fail this attempt. A full-history slot
        # check can fall back to an older contradiction after a vague reply.
        check = slot_check(self.scenario, CallTranscript(turns=[reply]), [reply.id])
        current = set(check.get("contradictions", ()))
        corrected = set()
        if self.previous and caller.state == "sent":
            spoken = facts(caller.text, self.scenario.locale)
            target = self.scenario.appointment
            if "date" in self.previous and set(spoken.dates) == {target.requested_date}:
                corrected.add("date")
            if "time" in self.previous and set(spoken.times) == {target.requested_time}:
                corrected.add("time")
        self.previous = current
        failed = corrected & current
        prior = self.streaks
        self.streaks = {slot: prior.get(slot, 0) + 1 for slot in failed}
        if not corrected:
            return False

        self.evidence.attempts.append(CorrectionAttempt(
            caller_turn_id=caller.id, reply_turn_id=reply.id,
            corrected_slots=sorted(corrected), contradicted_again=sorted(failed),
        ))
        counts = self.evidence.registry_counts
        counts["EFFORT-005"] += 1
        # Two repeated cycles establish one loop, even if both slots are wrong.
        if max(self.streaks.values(), default=0) == 2:
            counts["EFFORT-006"] += 1
        self.evidence.stop_slots = sorted(
            slot for slot, length in self.streaks.items() if length >= self.evidence.limit
        )
        return bool(self.evidence.stop_slots)
