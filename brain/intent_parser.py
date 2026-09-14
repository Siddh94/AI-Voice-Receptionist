"""Intent parser: analyzes caller utterances for booking requests, dates, table types, and language."""
from __future__ import annotations

import re
from typing import Optional

BOOK_RE = re.compile(
    r"\b("
    r"book|reserve|reservation|table for|party of|"
    r"preferred\s+table|stage\s*side|cover\s*charge|"
    r"confirm (a |my )?table"
    r")\b",
    re.I,
)

DATE_STRONG_RE = re.compile(
    r"\b("
    r"today|tonight|tomorrow|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"mon|tue|wed|thu|fri|sat|sun|"
    r"one\s+hour|two\s+hours|half\s+an?\s+hour|an?\s+hour|"
    r"from\s+now|later\s+today|this\s+evening|this\s+afternoon|"
    r"this\s+morning|this\s+weekend|"
    r"\d{1,2}([:.]?\d{2})?\s*(am|pm)|"
    r"\d{1,2}\s*(am|pm)|"
    r"\d{1,2}\s*o'?clock|"
    r"\d{1,2}(st|nd|rd|th)"
    r")\b",
    re.I,
)

TABLE_CAT_RE = re.compile(
    r"\b(vip|preferred|stage\s*side|general|generic|normal|regular)\b",
    re.I,
)

TABLE_CHOICE_RE = re.compile(
    r"^\s*("
    r"vip|preferred|stage\s*side|general|generic|normal|regular|"
    r"(i\s+want\s+)?(a\s+)?(vip|preferred|general|stage\s*side)\s*(table|one|please)?"
    r")[\s.!?]*$",
    re.I,
)

ACK_RE = re.compile(
    r"^(ok|okay|okk|yes|yeah|yep|hmm|uh|um|ah|please|hi|hello|haan|ji|"
    r"theek|thik|sure|right|alright)[\s.!?]*$",
    re.I,
)

HINDI_INDICATORS_RE = re.compile(
    r"\b("
    r"hindi|hinglish|batao|bataiye|bolo|samjhao|kya|kaise|kab|kitna|kitni|kitne|"
    r"hai|hain|ho|hoon|hoga|hangi|haan|ji|nahi|nahin|chahiye|kardo|karna|karni|"
    r"rupe|rupaye|hazaar|hazar|aaspas|din|raat|ko|se|me|main|par|ka|ki|ke|"
    r"samajh|raha|rahi|rahe|chahiye|pata|bolo"
    r")\b",
    re.I,
)


def is_acknowledgment(text: str) -> bool:
    """True if utterance is a filler/backchannel like 'ok', 'yes', 'hmm'."""
    return bool(ACK_RE.match((text or "").strip()))


def is_info_question(msg: str) -> bool:
    """True if guest is asking an informative question rather than deciding a booking slot."""
    low = (msg or "").lower()
    if re.search(r"\b(what|what'?s|whats|how|tell|explain|difference|include|means)\b", low):
        return True
    if low.strip().endswith("?"):
        return True
    return False


def parse_booking_slots(history_text: str, latest_user: str = "") -> dict[str, bool]:
    """Inspects accumulated conversation text to see which booking slots are satisfied."""
    book_intent = bool(BOOK_RE.search(history_text))
    has_when = bool(DATE_STRONG_RE.search(history_text))
    latest = (latest_user or "").strip()
    clear_choice = bool(TABLE_CHOICE_RE.match(latest))
    has_table = clear_choice or (
        book_intent and bool(TABLE_CAT_RE.search(history_text)) and not is_info_question(latest)
    )
    return {
        "has_when": has_when,
        "has_table": has_table,
        "book_intent": book_intent,
    }


def is_hindi_session(history: Optional[list[dict]], user_message: str) -> bool:
    """Detects if guest prefers Hindi or Hinglish."""
    user_turns = [user_message or ""]
    for turn in history or []:
        if turn.get("role") == "user":
            user_turns.append(turn.get("content") or "")
    full_text = " ".join(user_turns).lower()
    if "hindi" in full_text or "hinglish" in full_text:
        return True
    msg = (user_message or "").lower()
    hits = len(HINDI_INDICATORS_RE.findall(msg))
    return hits >= 2 or ("hindi" in msg)
