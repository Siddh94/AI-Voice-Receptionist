"""Short hold phrases spoken while the brain answers."""
from __future__ import annotations

import random
import re

_HINDI_HINT = re.compile(
    r"[\u0900-\u097F]|\b(haan|ji|theek|thik|batao|kitna|kab|kya|nahi|namaste)\b",
    re.I,
)

_EN = (
    "Sure.",
    "Okay.",
    "Got it.",
    "One moment.",
    "Right.",
    "Let me check.",
)

_HI = (
    "Zaroor.",
    "Theek hai.",
    "Ji, ek second.",
    "Okay.",
    "Haan.",
)


def pick_filler(user_text: str = "") -> str:
    """Pick a short spoken acknowledger so the line never goes silent."""
    pool = _HI if _HINDI_HINT.search(user_text or "") else _EN
    return random.choice(pool)
