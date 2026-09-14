#!/usr/bin/env python3
"""
Standalone Voice Reception Phone Worker:
Inbound PSTN -> Plivo -> SIP -> LiveKit -> Sarvam STT/TTS -> Local Voice Brain.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# Ensure root of standalone-voice-agent is on python path
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

load_dotenv(_ROOT / ".env")

from livekit.agents import Agent, AgentSession, JobContext, JobProcess, StopResponse, WorkerOptions, cli
from livekit.plugins import silero

from brain.agent_brain import VoiceAgentBrain, build_system_prompt, get_time_of_day_greeting
from brain.text_normalizer import speak_for_phone
from storage.database import SessionLocal, init_db
from storage.repository import VoiceCallLogRepository, VoiceConfigRepository, VoiceEventRepository
from worker.local_llm import LocalVoiceLLM
from worker.voice_tree_core import VoiceCoreManager

logger = logging.getLogger("voice_agent.worker")

AGENT_NAME = os.getenv("VOICE_AGENT_NAME", "thalassa-voice")
DEFAULT_TENANT = os.getenv("VOICE_TENANT", "thalassa_goa")

voice_core: VoiceCoreManager | None = None
_LISTEN_PROMPT = "Please go ahead. I am listening."
_SHORT_UTTERANCE = re.compile(
    r"^(ok|okay|okk|yes|yeah|yep|hmm|uh|um|ah|please|hi|hello|haan|ji|"
    r"wait|stop|hold|sorry|actually|one\s+sec|excuse\s+me)[\s.!?]*$",
    re.I,
)


def _sip_attr(participant, *keys: str) -> str | None:
    attrs = getattr(participant, "attributes", None) or {}
    for key in keys:
        val = attrs.get(key)
        if val:
            return str(val)
    return None


def resolve_tenant_from_call(ctx: JobContext) -> str:
    """Inspects SIP metadata on the incoming call to resolve tenant ID."""
    did = None
    for p in ctx.room.remote_participants.values():
        did = _sip_attr(
            p,
            "sip.trunkPhoneNumber",
            "sip.trunkPhoneNumberE164",
            "sip.to",
            "sip.phoneNumber",
        )
        if did:
            break

    if did:
        db = SessionLocal()
        try:
            cfg = VoiceConfigRepository(db).get_by_did(did)
            if cfg:
                logger.info("Resolved DID %s -> tenant %s", did, cfg.tenant)
                return cfg.tenant
        except Exception as exc:
            logger.warning("DID resolution failed (%s): %s", did, exc)
        finally:
            db.close()

    return DEFAULT_TENANT


def _make_tts():
    assert voice_core is not None, "Voice tree core not initialized"
    return voice_core.get_tts()


def _make_stt():
    assert voice_core is not None, "Voice tree core not initialized"
    return voice_core.get_stt()


def prewarm(proc: JobProcess) -> None:
    """Prewarms models and audio pipelines in idle worker process."""
    global voice_core
    init_db()
    voice_core = VoiceCoreManager()
    logger.info("Worker prewarm complete: %s", voice_core.summary())
    proc.userdata["tts_factory"] = _make_tts
    proc.userdata["stt_factory"] = _make_stt
    proc.userdata["vad"] = silero.VAD.load()


def _utterance_needs_listen_prompt(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return True
    words = re.findall(r"[A-Za-z0-9']+", t)
    if len(words) <= 2:
        return True
    return bool(_SHORT_UTTERANCE.match(t))


class ReceptionAgent(Agent):
    def __init__(self, *, greeting: str, instructions: str):
        self._greeting = greeting
        self._barge_in_pending = False
        self._agent_speaking = False
        super().__init__(instructions=instructions, allow_interruptions=True)

    async def on_enter(self) -> None:
        await self.session.say(
            speak_for_phone(self._greeting),
            allow_interruptions=False,
        )

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        text = (getattr(new_message, "text_content", None) or "").strip()
        if self._barge_in_pending and _utterance_needs_listen_prompt(text):
            self._barge_in_pending = False
            logger.info("Barge-in fragment received -> prompting guest to finish speaking")
            await self.session.say(
                speak_for_phone(_LISTEN_PROMPT),
                allow_interruptions=True,
            )
            raise StopResponse()
        self._barge_in_pending = False


async def entrypoint(ctx: JobContext) -> None:
    call_start_time = time.time()
    db = SessionLocal()
    tenant = DEFAULT_TENANT
    caller_phone = None

    try:
        await ctx.connect()
        tenant = resolve_tenant_from_call(ctx)
        logger.info("Call joined room=%s agent=%s tenant=%s", ctx.room.name, AGENT_NAME, tenant)

        for p in ctx.room.remote_participants.values():
            caller_phone = _sip_attr(p, "sip.from", "sip.callerId", "sip.phoneNumber")
            if caller_phone:
                break

        cfg = VoiceConfigRepository(db).get(tenant)
        events = [
            {"title": e.title, "description": e.description, "starts_at": str(e.starts_at)}
            for e in VoiceEventRepository(db).list_by_tenant(tenant, upcoming_only=True)
        ]

        display_name = (cfg.display_name if cfg and cfg.display_name else None) or "Thalassa Siolim"
        greeting = (cfg.greeting if cfg and cfg.greeting else None) or get_time_of_day_greeting(display_name)
        instructions = build_system_prompt(display_name, events, extra_instructions=(cfg.system_prompt_extra if cfg else "") or "")

        global voice_core
        if voice_core is None:
            voice_core = VoiceCoreManager()

        tts = (ctx.proc.userdata.get("tts_factory") or _make_tts)()
        stt = (ctx.proc.userdata.get("stt_factory") or _make_stt)()
        vad = ctx.proc.userdata.get("vad") or silero.VAD.load()

        brain = VoiceAgentBrain(tenant=tenant)
        llm = LocalVoiceLLM(brain=brain)

        session = AgentSession(
            stt=stt,
            llm=llm,
            tts=tts,
            vad=vad,
            aec_warmup_duration=None,
            user_away_timeout=None,
            turn_handling={
                "turn_detection": "vad",
                "endpointing": {
                    "mode": "fixed",
                    "min_delay": 0.75,
                    "max_delay": 1.8,
                },
                "interruption": {
                    "enabled": True,
                    "mode": "vad",
                    "min_duration": 0.12,
                    "min_words": 0,
                    "false_interruption_timeout": 0.8,
                    "resume_false_interruption": False,
                },
                "preemptive_generation": {"enabled": False},
            },
        )

        agent = ReceptionAgent(greeting=greeting, instructions=instructions)

        @session.on("agent_state_changed")
        def _on_agent_state(ev) -> None:
            new_state = getattr(ev, "new_state", None)
            agent._agent_speaking = new_state == "speaking"

        @session.on("user_state_changed")
        def _on_user_state(ev) -> None:
            if getattr(ev, "new_state", None) != "speaking":
                return
            if agent._agent_speaking:
                agent._barge_in_pending = True
                logger.info("Barge-in detected - interrupting agent speech")
                try:
                    session.interrupt(force=True)
                except Exception as exc:
                    logger.warning("Interruption failed: %s", exc)

        await session.start(agent=agent, room=ctx.room)

    except Exception as exc:
        logger.exception("CRITICAL: Call session crashed: %s", exc)
        raise
    finally:
        # Save call log
        try:
            duration = int(time.time() - call_start_time)
            VoiceCallLogRepository(db).create(
                tenant=tenant,
                caller_phone=caller_phone,
                duration_seconds=duration,
                call_summary="Phone session completed",
            )
            db.commit()
        except Exception as log_exc:
            logger.warning("Failed to save call log: %s", log_exc)
        finally:
            db.close()


def main() -> None:
    required = ["LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")

    init_db()
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            prewarm_fnc=prewarm,
            agent_name=AGENT_NAME,
            num_idle_processes=1,
        )
    )


if __name__ == "__main__":
    main()
