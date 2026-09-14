"""WhatsApp booking handoff generator: prepares spoken scripts and wa.me deep-links."""
from __future__ import annotations

import urllib.parse
from typing import Any, Optional
from sqlalchemy.orm import Session

from brain.text_normalizer import speak_for_phone
from storage.repository import VoiceConfigRepository

_HANDOFF_SAME_NUMBER_EN = (
    "Please send Hi on WhatsApp to the same number you called. "
    "Our team can help you there."
)
_HANDOFF_SAME_NUMBER_HI = (
    "Kripya jis number par aapne call kiya hai, us par WhatsApp par Hi bhej dein. "
    "Hamari team wahan aapki help karegi."
)


def normalize_e164(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    cleaned = "".join(c for c in phone if c.isdigit() or c == "+")
    if not cleaned.startswith("+") and len(cleaned) == 10:
        cleaned = "+91" + cleaned
    return cleaned


def build_handoff_spoken(
    session: Session,
    tenant: str,
    summary: str = "",
    is_hindi: bool = False,
) -> dict[str, Any]:
    """Guest-messages-first handoff script."""
    cfg = VoiceConfigRepository(session).get(tenant)
    wa = normalize_e164(cfg.whatsapp_e164 if cfg else None)
    template = (cfg.handoff_template if cfg and cfg.handoff_template else None) or "Hi"
    hint = template.replace("{summary}", (summary or "").strip()).strip() or "Hi"

    prompt_text = _HANDOFF_SAME_NUMBER_HI if is_hindi else _HANDOFF_SAME_NUMBER_EN

    digits = "".join(c for c in (wa or "") if c.isdigit())
    wa_url = (
        f"https://wa.me/{digits}?text={urllib.parse.quote(hint)}"
        if digits
        else None
    )

    return {
        "spoken_prompt": speak_for_phone(prompt_text),
        "whatsapp_e164": wa,
        "hint_text": hint,
        "wa_me_url": wa_url,
        "guest_must_message_first": True,
    }
