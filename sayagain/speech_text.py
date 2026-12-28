"""Deterministic speech forms for explicit numeric dates/times."""

import re
from sayagain import english
from sayagain.appointments import DATE_RE, NUMERIC_DATE_RE, ISO_DATE_RE, MONTHS

SMALL = [
    "null",
    "eins",
    "zwei",
    "drei",
    "vier",
    "fünf",
    "sechs",
    "sieben",
    "acht",
    "neun",
    "zehn",
    "elf",
    "zwölf",
    "dreizehn",
    "vierzehn",
    "fünfzehn",
    "sechzehn",
    "siebzehn",
    "achtzehn",
    "neunzehn",
]
TENS = {
    20: "zwanzig",
    30: "dreißig",
    40: "vierzig",
    50: "fünfzig",
    60: "sechzig",
    70: "siebzig",
    80: "achtzig",
    90: "neunzig",
}
ORDINAL = {1: "ersten", 3: "dritten", 7: "siebten", 8: "achten"}


def number(n: int) -> str:
    if n < 20:
        return SMALL[n]
    if n < 100:
        tens, units = divmod(n, 10)
        return (("ein" if units == 1 else SMALL[units]) + "und" if units else "") + TENS[tens * 10]
    if n < 1000:
        return (
            ("ein" if n // 100 == 1 else number(n // 100))
            + "hundert"
            + (number(n % 100) if n % 100 else "")
        )
    if n < 10000:
        return (
            ("ein" if n // 1000 == 1 else number(n // 1000))
            + "tausend"
            + (number(n % 1000) if n % 1000 else "")
        )
    return str(n)


def ordinal(n: int) -> str:
    return ORDINAL.get(n, number(n) + ("ten" if n < 20 else "sten"))


def normalize_speech(text: str, locale="de-DE") -> str:
    if locale == "en-US":
        return english.speech(text)

    def named(m):
        if m[3] is None:
            return m.group()
        return f"{ordinal(int(m[1]))} {m[2]} {number(int(m[3]))}"

    text = DATE_RE.sub(named, text)

    def numeric(m):
        d, month, y = map(int, m.groups())
        if not (1 <= month <= 12 and 1 <= d <= 31):
            return m.group()
        return f"{ordinal(d)} {MONTHS[month - 1]} {number(y)}"

    text = NUMERIC_DATE_RE.sub(numeric, text)

    def iso(m):
        return f"{ordinal(int(m[3]))} {MONTHS[int(m[2]) - 1]} {number(int(m[1]))}"

    text = ISO_DATE_RE.sub(iso, text)
    text = re.sub(
        r"\b(\d{1,2})[:.](\d{2})(?:\s*Uhr)?\b",
        lambda m: f"{number(int(m[1]))} Uhr" + (" " + number(int(m[2])) if int(m[2]) else ""),
        text,
        flags=re.I,
    )
    text = re.sub(r"\b(\d{1,2})\s*Uhr\b", lambda m: f"{number(int(m[1]))} Uhr", text, flags=re.I)
    return text
