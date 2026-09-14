"""Phone speech text normalizer: formats answers for clear Sarvam TTS playback."""
from __future__ import annotations

import re

_EM_DASH = re.compile(r"[—–]+|--+")
_SLASH = re.compile(r"\s*/\s*")
_MULTI_SPACE = re.compile(r"\s+")
_MARKDOWN = re.compile(r"[*_`#>·]+")
_PAREN = re.compile(r"\([^)]*\)")
_DIGIT_WORDS = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}


def _spell_digit_group(group: str) -> str:
    return " ".join(_DIGIT_WORDS.get(ch, ch) for ch in group)


def speak_for_phone(text: str) -> str:
    """Normalize replies so TTS doesn't stumble on punctuation, markdown, or run-on numbers."""
    if not text:
        return text
    t = text.strip()
    t = _MARKDOWN.sub("", t)
    t = _EM_DASH.sub(". ", t)
    t = _SLASH.sub(" or ", t)
    t = _PAREN.sub("", t)
    t = t.replace("&", " and ")

    # Currency and numbers
    t = re.sub(r"₹\s*", "rupees ", t)
    t = re.sub(r"\b(\d+)\s*k\b", r"\1 thousand", t, flags=re.I)
    t = re.sub(r"\b40,?000\b", "forty thousand", t)
    t = re.sub(r"\b40000\b", "forty thousand", t)
    t = re.sub(r"\b2,?000\b", "two thousand", t)
    t = re.sub(r"\b2000\b", "two thousand", t)

    # +91 / 10-digit WhatsApp numbers -> digit groups for TTS clarity
    t = re.sub(
        r"\+?\s*91[\s\-]*(\d{5})[\s\-]*(\d{5})",
        lambda m: f"plus nine one, {_spell_digit_group(m.group(1))}, {_spell_digit_group(m.group(2))}",
        t,
    )
    t = re.sub(
        r"\b(\d{5})[\s\-]?(\d{5})\b",
        lambda m: f"{_spell_digit_group(m.group(1))}, {_spell_digit_group(m.group(2))}",
        t,
    )

    # Phonetic clarity helpers
    t = re.sub(r"\bMon\b", "Monday", t)
    t = re.sub(r"\bTue\b", "Tuesday", t)
    t = re.sub(r"\bWed\b", "Wednesday", t)
    t = re.sub(r"\bThu\b", "Thursday", t)
    t = re.sub(r"\bFri\b", "Friday", t)
    t = re.sub(r"\bSat\b", "Saturday", t)
    t = re.sub(r"\bSun\b", "Sunday", t)
    t = re.sub(r"\bVIP\b", "V I P", t)
    t = re.sub(r"\bWhatsApp\b", "WhatsApp", t)
    t = _MULTI_SPACE.sub(" ", t).strip()
    if t and t[-1] not in ".!?":
        t += "."
    return t
