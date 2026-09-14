"""LiveKit LLM adapter that connects directly to the in-process VoiceAgentBrain."""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any

from livekit.agents import APIConnectionError, APIConnectOptions, llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN, NotGivenOr

from brain.agent_brain import VoiceAgentBrain
from brain.text_normalizer import speak_for_phone

logger = logging.getLogger("voice_agent.worker.llm")

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _history_and_latest(chat_ctx: llm.ChatContext) -> tuple[str, list[dict[str, str]]]:
    """Extract latest user utterance + prior turns for the chat brain."""
    turns: list[dict[str, str]] = []
    for item in chat_ctx.items:
        if getattr(item, "type", None) != "message":
            continue
        role = getattr(item, "role", None)
        if role not in ("user", "assistant"):
            continue
        text = (getattr(item, "text_content", None) or "").strip()
        if not text:
            continue
        turns.append({"role": role, "content": text})

    latest = ""
    history: list[dict[str, str]] = []
    if turns and turns[-1]["role"] == "user":
        latest = turns[-1]["content"]
        history = turns[:-1]
    elif turns:
        latest = "Please greet the caller briefly."
        history = turns
    return latest, history


def _sentence_chunks(text: str) -> list[str]:
    """Split into sentences so TTS can start streaming sentence 1 immediately."""
    t = (text or "").strip()
    if not t:
        return []
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(t) if p.strip()]
    return parts or [t]


class LocalVoiceLLM(llm.LLM):
    """Direct, in-process LiveKit LLM adapter (Zero loopback HTTP latency)."""

    def __init__(self, brain: VoiceAgentBrain):
        super().__init__()
        self._brain = brain

    @property
    def model(self) -> str:
        return "voice-agent-brain"

    @property
    def provider(self) -> str:
        return "local"

    def chat(
        self,
        *,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool] | None = None,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
        parallel_tool_calls: NotGivenOr[bool] = NOT_GIVEN,
        tool_choice: NotGivenOr[llm.ToolChoice] = NOT_GIVEN,
        extra_kwargs: NotGivenOr[dict[str, Any]] = NOT_GIVEN,
    ) -> llm.LLMStream:
        return _LocalVoiceChatStream(
            self,
            chat_ctx=chat_ctx,
            tools=tools or [],
            conn_options=conn_options,
        )


class _LocalVoiceChatStream(llm.LLMStream):
    @property
    def _brain(self) -> VoiceAgentBrain:
        return self._llm._brain  # type: ignore[attr-defined]

    async def _run(self) -> None:
        latest, history = _history_and_latest(self._chat_ctx)
        if not latest:
            latest = "Hello"

        try:
            # Execute chat turn directly in async threadpool to keep audio event loop non-blocking
            loop = asyncio.get_event_loop()
            data = await loop.run_in_executor(None, self._brain.chat_turn, latest, history)
        except Exception as exc:
            logger.exception("Voice brain execution failed")
            raise APIConnectionError(f"Voice brain failed: {exc}") from exc

        reply = (data.get("reply") or "").strip()
        if not reply:
            reply = "Sorry, I did not catch that. Could you please say that again?"

        reply = speak_for_phone(reply)
        logger.info(
            "brain reply mode=%s route=%s brain_ms=%s len=%s",
            data.get("mode"),
            data.get("route"),
            data.get("brain_ms"),
            len(reply),
        )

        chunk_id = f"voice-{uuid.uuid4().hex[:10]}"
        sentences = _sentence_chunks(reply)
        for i, sentence in enumerate(sentences):
            piece = sentence if i == 0 else f" {sentence}"
            self._event_ch.send_nowait(
                llm.ChatChunk(
                    id=chunk_id,
                    delta=llm.ChoiceDelta(role="assistant", content=piece),
                )
            )
