"""Conservative parsing of explicit English and German appointment facts, never inferred from goals."""

import re
from sayagain import english
from datetime import date, time
from dataclasses import dataclass, field
from sayagain.models import Scenario, CallTranscript

MONTHS = [
    "januar",
    "februar",
    "märz",
    "april",
    "mai",
    "juni",
    "juli",
    "august",
    "september",
    "oktober",
    "november",
    "dezember",
]
MONTH_PATTERN = "|".join(MONTHS)
DATE_RE = re.compile(r"\b(\d{1,2})\.?(?:\s+)(" + MONTH_PATTERN + r")(?:\s+(\d{4}))?\b", re.I)
NUMERIC_DATE_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
CLOCK_RE = re.compile(r"\b(\d{1,2})[:.](\d{2})(?:\s*Uhr)?\b", re.I)
HOUR_RE = re.compile(r"\b(\d{1,2})\s*Uhr(?:\s+(\d{1,2}))?\b", re.I)


@dataclass
class Facts:
    dates: list[date] = field(default_factory=list)
    times: list[time] = field(default_factory=list)
    uncertain: bool = False


def facts(text: str, locale="de-DE") -> Facts:
    if locale == "en-US":
        return english.extract(text, Facts())
    result = Facts()
    masked = text
    spans = []
    for pattern in (DATE_RE, NUMERIC_DATE_RE, ISO_DATE_RE):
        for match in pattern.finditer(text):
            if any(match.start() < b and match.end() > a for a, b in spans):
                continue
            spans.append(match.span())
            try:
                if pattern is DATE_RE:
                    day, month, year = match.groups()
                    if year is None:
                        result.uncertain = True
                        continue
                    value = date(int(year), MONTHS.index(month.casefold()) + 1, int(day))
                elif pattern is NUMERIC_DATE_RE:
                    day, month, year = map(int, match.groups())
                    value = date(year, month, day)
                else:
                    value = date.fromisoformat(match.group())
                result.dates.append(value)
            except ValueError:
                result.uncertain = True
    for a, b in sorted(spans, reverse=True):
        masked = masked[:a] + " " * (b - a) + masked[b:]
    clock_spans = []
    clock_values = []
    for pattern in (CLOCK_RE, HOUR_RE):
        for match in pattern.finditer(masked):
            if any(match.start() < b and match.end() > a for a, b in clock_spans):
                continue
            clock_spans.append(match.span())
            try:
                clock_values.append((match.start(), time(int(match[1]), int(match[2] or 0))))
            except ValueError:
                result.uncertain = True
    result.times = [value for _, value in sorted(clock_values)]
    # Unsupported relative/colloquial time or vague ranges must not become an exact fact.
    if re.search(r"\b(halb|viertel|ungefähr|circa|zwischen|oder)\b", text, re.I):
        result.uncertain = True
    return result


def confirmation_facts(text: str, locale="de-DE") -> Facts:
    if locale == "en-US":
        result = facts(text, locale)
        destination = english.target(text)
        if destination != text:
            target = facts(destination, locale)
            if target.dates:
                result.dates = target.dates
            # A source time alone cannot establish the destination time.
            result.times = target.times
            if not target.times:
                result.uncertain = True
        return result
    result = facts(text)
    # Explicit destination follows "auf" or an action's "um" phrase.
    suffix = re.split(r"\bauf\b", text, flags=re.I)
    if len(suffix) == 1:
        suffix = re.split(
            r"\b(?:wurde|wird|ist)\s+(?:(?:erfolgreich|jetzt|nun)\s+)?um\s+", text, flags=re.I
        )
    if len(suffix) > 1:
        target = facts(re.split(r"\bvon\b", suffix[-1], maxsplit=1, flags=re.I)[0])
        if target.dates:
            result.dates = target.dates
        if target.times:
            result.times = target.times
        result.uncertain = result.uncertain or target.uncertain
    else:
        # "Termin ... um 13:30 wurde erfolgreich von 10:00 versetzt": the
        # old time follows the action's explicit "von", not the destination.
        prefix = re.split(r"\bwurde\s+(?:erfolgreich\s+)?von\s+", text, flags=re.I)
        if len(prefix) > 1:
            target = facts(prefix[0])
            if target.dates:
                result.dates = target.dates
            if target.times:
                result.times = target.times
    return result


def slot_check(scenario: Scenario, transcript: CallTranscript, evidence_ids: list[str]) -> dict:
    appointment = scenario.appointment
    if appointment is None:
        return {"status": "unavailable", "reason": "No structured appointment expectations"}
    candidates = []
    for turn in transcript.turns:
        if turn.speaker == "bot":
            explicit = facts(turn.text, scenario.locale)
            if explicit.dates or explicit.times or explicit.uncertain:
                candidates.append(turn)
    if not candidates:
        return {"status": "unknown", "reason": "No explicit bot date/time confirmation"}
    latest = candidates[-1]
    parsed = confirmation_facts(latest.text, scenario.locale)
    expected = {
        "date": appointment.requested_date.isoformat(),
        "time": appointment.requested_time.strftime("%H:%M"),
    }
    dates = list(dict.fromkeys(parsed.dates))
    times = list(dict.fromkeys(parsed.times))
    actual = {
        "date": dates[0].isoformat() if len(dates) == 1 else None,
        "time": times[0].strftime("%H:%M") if len(times) == 1 else None,
    }
    result = {
        "status": "unknown",
        "turn_id": latest.id,
        "expected": expected,
        "actual": actual,
        "contradictions": [],
    }
    for key in expected:
        if actual[key] is not None and actual[key] != expected[key]:
            result["contradictions"].append(key)
    if result["contradictions"]:
        result["status"] = "contradicted"
        return result
    if scenario.locale == "en-US":
        # Confirmation can refer to availability alone. In that case require
        # an independent booking action or explicit appointment confirmation.
        statement = re.sub(r"\bi\s+can\s+confirm\b", "confirmed", latest.text, flags=re.I)
        if re.search(r"\b(available|availability|free|open|openings?)\b", statement, re.I):
            affirmative = re.search(
                r"\b(?:booked|rescheduled|moved|scheduled|changed)\s+(?:your|the|an?)\s+"
                r"(?:appointment|booking|visit|slot)\b"
                r"|\b(?:appointment|booking|visit|slot)\s+(?:is|was|has been)\s+(?:now\s+)?"
                r"(?:confirmed(?!\s+(?:as\s+)?(?:available|free|open)\b)|booked|rescheduled|moved|scheduled|changed|set)\b"
                r"|\bconfirmed\s+your\s+(?:appointment|booking)\s+(?:for|on|at)\b"
                r"(?![^.!?;]*\b(?:available|availability|free|open|openings?)\b)",
                statement, re.I,
            )
        else:
            affirmative = re.search(
                r"\b(confirmed|rescheduled|booked|moved|scheduled|changed|set)\b", statement, re.I
            )
        negative = re.search(
            r"\b(not|no|never|unable|cannot|sorry|pending|if|unless|would|could|can|will|may(?!\s+\d)|might|"
            r"subject\s+to|provided(?:\s+that)?|assuming|depending\s+on|as\s+long\s+as|"
            r"conditional(?:ly)?|tentatively|provisionally|awaiting|once|unavailable|"
            r"fully[\s-]+booked|checking|check|cancelled|canceled|tentative|proposed|unconfirmed)\b|n['’]t\b",
            statement, re.I,
        )
        # "Later" can qualify the act of confirming or simply describe the slot.
        if re.search(
            r"\bi\s+can\s+confirm\b[^.!?;]*?\blater\b(?!\s+(?:appointment|time|slot)\b)",
            latest.text, re.I,
        ):
            negative = True
    else:
        affirmative = re.search(
            r"\b(bestätigt|eingetragen|verschoben|umgestellt|vereinbart|festgelegt|umgesetzt|gebucht|verlegt|versetzt|umgelegt)\b",
            latest.text,
            re.I,
        )
        if re.search(r"\bist\s+(?:nun\s+)?korrekt\b", latest.text, re.I):
            affirmative = True
        # Tolerate this observed broken-German past-tense form only with its auxiliary.
        if re.search(r"\bwurde\s+(?:erfolgreich\s+)?verschieben\b", latest.text, re.I):
            affirmative = True
        if re.search(r"\b(verfügbar\w*|frei(?:e[nrms]?)?)\b", latest.text, re.I):
            affirmative = re.search(
                r"\b(gebucht|eingetragen|vereinbart|verschoben|verlegt)\b"
                r"|\btermin\s+(?:(?:ist|wurde)\s+)?(?:nun\s+)?bestätigt\b",
                latest.text, re.I,
            )
        negative = re.search(
            r"\b(nicht|kein\w*|leider|prüfe|prüfen|storniert|abgesagt|wenn|falls|würde|könnte|kann|können|wird|geplant)\b",
            latest.text,
            re.I,
        )
    if latest.id not in evidence_ids:
        result["reason"] = "Latest explicit bot facts are not cited"
    elif "?" in latest.text or not affirmative or negative:
        result["reason"] = "No affirmative final confirmation"
    elif parsed.uncertain or len(dates) != 1 or len(times) != 1:
        result["reason"] = "Missing, unsupported or ambiguous date/time"
    else:
        result["status"] = "matched"
    return result


def caller_fidelity(value, scenario: Scenario, transcript: CallTranscript):
    a = scenario.appointment
    if a is None:
        return value
    if value.done:
        check = slot_check(
            scenario, transcript, [t.id for t in transcript.turns if t.speaker == "bot"]
        )
        if check["status"] != "matched":
            if check["status"] == "contradicted":
                raise ValueError(
                    f"Do not end: correct the contradictory appointment facts: {check}"
                )
            raise ValueError(
                "Do not end: ask for an affirmative full appointment confirmation. Do not claim matching dates/times are wrong."
            )
        return value
    surname = a.doctor.split()[-1]
    if not transcript.turns and not re.search(
        r"\b" + re.escape(surname) + r"\b", value.utterance, re.I
    ):
        raise ValueError(f"First request must name the appointment doctor: {a.doctor}")
    # In "the doctor is Dr. Schneider", the title introduces the surname.
    named = re.findall(
        r"\b(?:doctor\s+is\s+(?:Dr\.?\s+)?|(?:Dr\.?|Doktor|Doctor)\s+)([\w-]+)",
        value.utterance,
        re.I,
    )
    if any(name.casefold() != surname.casefold() for name in named):
        raise ValueError(f"Preserve the appointment doctor's name: {a.doctor}")
    check = slot_check(scenario, transcript, [t.id for t in transcript.turns if t.speaker == "bot"])
    correction = (
        r"\b(?:date|time|year)\b.*\b(?:wrong|incorrect)\b"
        if scenario.locale == "en-US" else r"\b(?:datum|uhrzeit|jahr)\b.*\bfalsch\b"
    )
    if check["status"] == "matched" and re.search(correction, value.utterance, re.I):
        raise ValueError(
            f"Do not invent a date/time correction: the bot already confirmed {check['actual']}"
        )
    parsed = facts(value.utterance, scenario.locale)
    if parsed.uncertain:
        raise ValueError("Use explicit unambiguous dates and times")
    if any(d not in (a.original_date, a.requested_date) for d in parsed.dates):
        raise ValueError("Caller changed the appointment date/year")
    if any(t not in (a.original_time, a.requested_time) for t in parsed.times):
        raise ValueError("Caller changed or rounded the appointment time")
    if not transcript.turns and (
        a.requested_date not in parsed.dates or a.requested_time not in parsed.times
    ):
        raise ValueError(
            "First request must explicitly preserve the requested full date/year and target time"
        )
    # Distinguish an old-time reference from an explicit replacement time.
    if scenario.locale == "en-US":
        destination = english.target(value.utterance)
        if destination != value.utterance:
            target = facts(destination, scenario.locale)
            if any(d != a.requested_date for d in target.dates):
                raise ValueError("Wrong replacement date")
            if any(t != a.requested_time for t in target.times):
                raise ValueError("Wrong replacement time")
    elif re.search(r"\bauf\b", value.utterance, re.I):
        target = facts(re.split(r"\bauf\b", value.utterance, flags=re.I)[-1])
        if target.times and any(t != a.requested_time for t in target.times):
            raise ValueError("The replacement time must be the requested target time")
    if transcript.turns and transcript.turns[-1].speaker == "bot":
        last = confirmation_facts(transcript.turns[-1].text, scenario.locale)
        wrong_date = any(d != a.requested_date for d in last.dates)
        wrong_time = bool(last.times) and a.requested_time not in last.times
        if wrong_date and a.requested_date not in parsed.dates:
            raise ValueError("Correct the bot with the requested full date/year")
        if wrong_time and a.requested_time not in parsed.times:
            raise ValueError("Correct the bot with the requested target time")
    return value
