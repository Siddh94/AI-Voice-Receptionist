from __future__ import annotations
from dotenv import load_dotenv
load_dotenv()
"""Gemini LLM client provider abstraction."""

import json
import logging`nimport warnings`nwarnings.filterwarnings("ignore", category=FutureWarning)
import os
import re
from typing import Optional

logger = logging.getLogger("voice_agent.llm")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_VOICE_MODEL = os.getenv("GEMINI_VOICE_MODEL", "gemini-2.5-flash")

_INVENT_HINT_RE = re.compile(
    r"\b("
    r"valet|helicopter|pool|spa|buffet|brunch|happy\s*hour|"
    r"belly\s*dance|fire\s*show|sirtaki|zorba|led\s*show|"
    r"free\s+entry|no\s+cover|complimentary"
    r")\b",
    re.I,
)


def reply_looks_ungrounded(reply: str) -> bool:
    """True if model hallucinated unverified amenities or free covers."""
    if not reply:
        return False
    return bool(_INVENT_HINT_RE.search(reply))


def generate_reply(
    system_prompt: str,
    user_message: str,
    faq_hits: list[dict],
    history: list[dict],
    is_hindi: bool = False,
    model_name: Optional[str] = None,
) -> Optional[str]:
    """Queries Gemini to produce a grounded, spoken 1-2 sentence reception reply."""
    api_key = os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY
    if not api_key:
        logger.warning("GEMINI_API_KEY is not set.")
        return None

    model = model_name or os.getenv("GEMINI_VOICE_MODEL") or GEMINI_VOICE_MODEL
    faq_block = json.dumps(faq_hits, ensure_ascii=False)[:3500]

    hist = ""
    for turn in (history or [])[-4:]:
        role = turn.get("role", "user")
        hist += f"{role}: {turn.get('content', '')}\n"

    lang_instruction = (
        "CRITICAL LANGUAGE INSTRUCTION: The user is speaking in HINDI/HINGLISH or asked to speak in Hindi. "
        "You MUST respond ONLY in HINDI / HINGLISH. Do NOT use English."
        if is_hindi
        else "Respond in the exact language used by the caller."
    )

    prompt = (
        f"{system_prompt}\n\n{lang_instruction}\n\n"
        f"FAQ_HITS (use ONLY if relevant; otherwise ignore):\n{faq_block}\n\n"
        f"Recent conversation:\n{hist}\n"
        f"user: {user_message}\n"
        "assistant (1â€“2 spoken sentences only. "
        "Answer ONLY with facts from APPROVED FACTS or FAQ_HITS. "
        "If unsure or not listed, say you don't exactly know about that and ask them to "
        "send Hi on WhatsApp to the same number they called. "
        "Never invent. Never recite phone digits. Do not repeat greeting):"
    )

    # Try official google.genai first
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents=[prompt],
            config=types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=100,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        text = (getattr(resp, "text", None) or "").strip()
        text = re.sub(r"^[\s*â€¢\-]+", "", text)
        if text and not reply_looks_ungrounded(text):
            return text
        return None
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("google.genai call failed: %s, attempting fallback...", exc)

    # Fallback to google.generativeai
    try:
        import google.generativeai as genai_legacy

        genai_legacy.configure(api_key=api_key)
        gen_model = genai_legacy.GenerativeModel(model)
        resp = gen_model.generate_content(
            prompt,
            generation_config={"temperature": 0.1, "max_output_tokens": 100},
        )
        text = (getattr(resp, "text", None) or "").strip()
        text = re.sub(r"^[\s*â€¢\-]+", "", text)
        if text and not reply_looks_ungrounded(text):
            return text
        return None
    except Exception as exc:
        logger.error("All Gemini providers failed: %s", exc)
        return None



