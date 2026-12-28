"""Explicit US calendar and clock forms shared by validation and caller speech."""

import re
from datetime import date, time

MONTHS = "January February March April May June July August September October November December".split()
NAMED = re.compile(
    r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4})\b)?", re.I
)
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
US = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b|\b(\d{1,2}):(\d{2})\b", re.I)


def calendar_date(match):
    if match.re is ISO:
        return date.fromisoformat(match[0])
    month, day, year = match.groups()
    if not year:
        raise ValueError("Missing year")
    return date(int(year), MONTHS.index(month.title()) + 1 if match.re is NAMED else int(month), int(day))


def clock_time(match):
    hour, minutes, period, military, mm = match.groups()
    if military:
        if 1 <= int(military) <= 12 and not military.startswith("0"):
            raise ValueError("Missing AM or PM")
        return time(int(military), int(mm))
    if not 1 <= int(hour) <= 12:
        raise ValueError("Invalid 12-hour clock")
    return time(int(hour) % 12 + 12 * (period.lower() == "p"), int(minutes or 0))


def extract(text, result):
    for pattern in (NAMED, US, ISO, CLOCK):
        for match in pattern.finditer(text):
            try:
                if pattern is CLOCK:
                    result.times.append(clock_time(match))
                else:
                    result.dates.append(calendar_date(match))
            except ValueError:
                result.uncertain = True
    if re.search(r"\b(around|about|approximately|between|or|tomorrow|noon|midnight|half|quarter)\b", text, re.I):
        result.uncertain = True
    return result


def target(text):
    # Only split an explicit destination. Ignore infinitives such as "to move".
    return re.split(r"\bto\s+(?=(?:on\s+|at\s+)?(?:" + "|".join(MONTHS) + r"|\d))", text, flags=re.I)[-1]


def describe(appointment):
    day, clock = appointment.requested_date, appointment.requested_time
    return (f"the appointment with {appointment.doctor} on {MONTHS[day.month - 1]} "
            f"{day.day}, {day.year} at {clock.hour % 12 or 12}:{clock.minute:02} "
            f"{'PM' if clock.hour >= 12 else 'AM'}")


SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()


def number(n):
    if n < 20:
        return SMALL[n]
    tens, units = divmod(n, 10)
    word = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")[tens]
    return word + ("-" + SMALL[units] if units else "")


def speech(text):
    def named(match):
        try:
            day = calendar_date(match)
        except ValueError:
            return match[0]
        if day.day <= 20:
            ordinal = ORDINALS[day.day - 1]
        elif day.day == 30:
            ordinal = "thirtieth"
        else:
            ordinal = number(day.day // 10 * 10) + "-" + ORDINALS[day.day % 10 - 1]
        century, year = divmod(day.year, 100)
        spoken_year = str(day.year)
        if century >= 10 and year >= 10:
            spoken_year = number(century) + " " + number(year)
        return f"{MONTHS[day.month-1]} {ordinal}, {spoken_year}"

    def clock(match):
        try:
            value = clock_time(match)
        except ValueError:
            return match[0]
        minute = ""
        if value.minute:
            minute = (" oh " if value.minute < 10 else " ") + number(value.minute)
        return f"{number(value.hour % 12 or 12)}{minute} {'P' if value.hour >= 12 else 'A'} M"

    for pattern in (NAMED, US, ISO):
        text = pattern.sub(named, text)
    return CLOCK.sub(clock, text)
