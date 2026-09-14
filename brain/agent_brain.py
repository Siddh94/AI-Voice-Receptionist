"""Voice agent multi-turn conversation brain with rule-based fast paths and Gemini RAG reasoning."""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from brain.handoff import build_handoff_spoken
from brain.intent_parser import (
    is_acknowledgment,
    is_hindi_session,
    is_info_question,
    parse_booking_slots,
)
from brain.llm_client import generate_reply
from brain.text_normalizer import speak_for_phone
from rag.faq_store import search_faqs
from storage.database import SessionLocal
from storage.repository import VoiceConfigRepository, VoiceEventRepository

logger = logging.getLogger("voice_agent.brain")

# Spoken booking dialog copies
_ASK_WHEN_EN = (
    "Live performances run every night. "
    "Monday to Wednesday from about nine thirty onward. "
    "Thursday to Sunday from about eight or eight thirty onward. "
    "What date, day, and time would you like to book?"
)
_ASK_WHEN_HI = (
    "Live shows har raat hote hain. "
    "Monday se Wednesday raat saade nau baje se. "
    "Thursday se Sunday raat aath ya saade aath baje se. "
    "Aap kis date, din aur time par book karna chahte hain?"
)

_ASK_TABLE_EN = (
    "General tables are two thousand rupees per seat — one standard seating option. "
    "V I P or preferred stage side tables begin around forty thousand for a preferred experience. "
    "Which would you like — general, or V I P preferred?"
)
_ASK_TABLE_HI = (
    "General table do hazaar rupaye per seat hai — standard seating option. "
    "VIP ya preferred stage-side table chalish hazaar ke aaspas se start hoti hai. "
    "Aapko konsi chahiye — general ya VIP preferred?"
)

_CONFIRM_BOOKING_EN = (
    "Got it. To complete your reservation, please send Hi on WhatsApp to the same number you called."
)
_CONFIRM_BOOKING_HI = (
    "Samajh gayi. Booking complete karne ke liye kripya jis number par aapne call kiya hai, "
    "us par WhatsApp par Hi bhej dein."
)

_UNKNOWN_EN = (
    "I don't exactly know about that. Please send Hi on WhatsApp to the same number you called, "
    "and our team will help you."
)
_UNKNOWN_HI = (
    "Mujhe iski poori jankari nahi hai. Kripya jis number par call kiya hai, "
    "us par WhatsApp par Hi bhej dein, hamari team aapki poori madad karegi."
)


def get_time_of_day_greeting(display_name: str = "our restaurant") -> str:
    try:
        hour = datetime.now(ZoneInfo("Asia/Kolkata")).hour
    except Exception:
        hour = datetime.now().hour
    if hour < 12:
        period = "Good morning"
    elif hour < 17:
        period = "Good afternoon"
    else:
        period = "Good evening"
    return f"{period}. Welcome to {display_name}. How can I help you today?"


def build_system_prompt(tenant_name: str, events: list[dict], extra_instructions: str = "") -> str:
    events_str = ""
    if events:
        events_str = "UPCOMING EVENTS:\n" + "\n".join(
            f"- {e.get('title')}: {e.get('description')} ({e.get('starts_at', '')})"
            for e in events
        )

    return (
        f"You are the friendly phone receptionist for {tenant_name}.\n"
        "VOICE STYLE: Warm, polite, concise restaurant host.\n"
        "RULES:\n"
        "1. Answer in at most 1 to 2 spoken sentences. Keep replies under 30 words.\n"
        "2. No markdown, no bullet points, no lists, no emojis, no URLs.\n"
        "3. GROUNDING: Answer strictly based on APPROVED FACTS and FAQ_HITS.\n"
        "4. If you do not know the answer, politely say you don't know and invite them to WhatsApp the restaurant.\n"
        "5. Do NOT invent prices, amenities, menus, or policies.\n"
        f"{events_str}\n"
        f"{extra_instructions}\n"
    )


class VoiceAgentBrain:
    def __init__(self, tenant: str = "thalassa_goa"):
        self.tenant = tenant

    def chat_turn(
        self,
        user_message: str,
        history: Optional[list[dict]] = None,
        db_session: Optional[Session] = None,
    ) -> dict[str, Any]:
        """Processes a single conversational turn from caller utterance."""
        t0 = time.perf_counter()
        session = db_session or SessionLocal()
        should_close = db_session is None

        try:
            msg = (user_message or "").strip()
            history = history or []
            is_hi = is_hindi_session(history, msg)

            if len(msg) < 2:
                clarify_reply = (
                    "Maaf kijiyega, main samajh nahi payi. Kripya dubara boliye."
                    if is_hi
                    else "Sorry, I did not catch that. Please say it again."
                )
                return {
                    "success": True,
                    "tenant": self.tenant,
                    "reply": speak_for_phone(clarify_reply),
                    "mode": "clarify",
                    "route": "clarify",
                    "brain_ms": int((time.perf_counter() - t0) * 1000),
                }

            # 1. Load tenant configuration and events
            cfg_repo = VoiceConfigRepository(session)
            cfg = cfg_repo.get(self.tenant)
            restaurant_name = (cfg.display_name if cfg and cfg.display_name else None) or self.tenant.replace("_", " ").title()

            events = [
                {"title": e.title, "description": e.description, "starts_at": str(e.starts_at)}
                for e in VoiceEventRepository(session).list_by_tenant(self.tenant, upcoming_only=True)
            ]

            # 2. Check for booking dialog flow
            user_texts = [turn.get("content", "") for turn in history if turn.get("role") == "user"]
            user_texts.append(msg)
            blob = " ".join(user_texts)

            slots = parse_booking_slots(blob, latest_user=msg)
            is_ack = is_acknowledgment(msg)

            # If user has an active booking conversation
            if slots["book_intent"]:
                if is_ack:
                    if not slots["has_when"]:
                        return self._response(_ASK_WHEN_HI if is_hi else _ASK_WHEN_EN, "collect_when", "booking_ack_when", t0)
                    if not slots["has_table"]:
                        return self._response(_ASK_TABLE_HI if is_hi else _ASK_TABLE_EN, "collect_table", "booking_ack_table", t0)

                if not slots["has_when"]:
                    return self._response(_ASK_WHEN_HI if is_hi else _ASK_WHEN_EN, "collect_when", "booking_when", t0)

                if not slots["has_table"]:
                    return self._response(_ASK_TABLE_HI if is_hi else _ASK_TABLE_EN, "collect_table", "booking_table", t0)

                # Both slots filled -> WhatsApp handoff
                handoff = build_handoff_spoken(session, self.tenant, summary="Reservation Request", is_hindi=is_hi)
                confirm_reply = _CONFIRM_BOOKING_HI if is_hi else _CONFIRM_BOOKING_EN
                return self._response(confirm_reply, "handoff", "booking_handoff", t0, handoff=handoff)

            # 3. Retrieve FAQs
            faq_hits = search_faqs(session, self.tenant, msg, top_k=3)

            # If top hit is strong keyword match, use directly
            if faq_hits and faq_hits[0].get("score", 0) >= 2.0:
                answer = faq_hits[0]["answer"]
                return self._response(answer, "faq_direct", "faq_match", t0, faq_hits=faq_hits)

            # 4. Generate with Gemini
            system_prompt = build_system_prompt(
                restaurant_name,
                events,
                extra_instructions=(cfg.system_prompt_extra if cfg else "") or "",
            )

            generated = generate_reply(
                system_prompt=system_prompt,
                user_message=msg,
                faq_hits=faq_hits,
                history=history,
                is_hindi=is_hi,
            )

            if generated:
                return self._response(generated, "llm_generated", "gemini", t0, faq_hits=faq_hits)

            # 5. Graceful fallback
            fallback = _UNKNOWN_HI if is_hi else _UNKNOWN_EN
            handoff = build_handoff_spoken(session, self.tenant, summary=msg, is_hindi=is_hi)
            return self._response(fallback, "fallback", "unknown_handoff", t0, handoff=handoff)

        finally:
            if should_close:
                session.close()

    def _response(
        self,
        reply: str,
        mode: str,
        route: str,
        t0: float,
        handoff: Optional[dict] = None,
        faq_hits: Optional[list] = None,
    ) -> dict[str, Any]:
        spoken = speak_for_phone(reply)
        return {
            "success": True,
            "tenant": self.tenant,
            "reply": spoken,
            "mode": mode,
            "route": route,
            "brain_ms": int((time.perf_counter() - t0) * 1000),
            "handoff": handoff,
            "faq_hits": faq_hits or [],
        }
