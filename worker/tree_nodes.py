"""
Fat-Tree Leaf and Aggregation Branch Nodes for STT/TTS providers.

Fat-Tree topology:
  Core (VoiceCoreManager)
    ├── STTBranchNode (Aggregation)
    │     ├── SmallestSTTLeaf (primary)
    │     └── SarvamSTTLeaf   (fallback)
    └── TTSBranchNode (Aggregation)
          ├── SmallestTTSLeaf (primary)
          └── SarvamTTSLeaf   (fallback)

Each Leaf wraps a LiveKit plugin STT/TTS instance.
Branch nodes resolve primary → fallback on construction error.
"""
from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from typing import Any, Optional

try:
    from livekit.plugins import smallestai
except ImportError:
    smallestai = None  # type: ignore

try:
    from livekit.plugins import sarvam
except ImportError:
    sarvam = None  # type: ignore

logger = logging.getLogger("voice_tree.nodes")


# ---------------------------------------------------------------------------
# Abstract Leaf Interfaces
# ---------------------------------------------------------------------------

class STTLeaf(ABC):
    """Abstract leaf node for a speech-to-text provider."""

    name: str = "base"

    @abstractmethod
    def create(self) -> Any:
        """Return a LiveKit-compatible STT instance."""

    def health_check(self) -> bool:
        """Return True if this leaf's API key / config looks valid."""
        return True


class TTSLeaf(ABC):
    """Abstract leaf node for a text-to-speech provider."""

    name: str = "base"

    @abstractmethod
    def create(self) -> Any:
        """Return a LiveKit-compatible TTS instance."""

    def health_check(self) -> bool:
        return True


def _is_valid_api_key(key: Optional[str]) -> bool:
    if not key:
        return False
    k = key.strip().lower()
    if k in ("", "your_smallest_api_key_here", "your_api_key_here", "your_key_here", "placeholder", "none", "null"):
        return False
    if "your_" in k or "change_me" in k:
        return False
    return True


# ---------------------------------------------------------------------------
# Smallest AI Leaf Nodes
# ---------------------------------------------------------------------------

class SmallestSTTLeaf(STTLeaf):
    name = "smallest"

    def __init__(self):
        self.model = os.getenv("SMALLEST_STT_MODEL", "pulse")
        lang = os.getenv("SMALLEST_STT_LANGUAGE", "multi")
        if lang.strip().lower() == "auto":
            lang = "multi"
        self.language = lang
        self.sample_rate = int(os.getenv("SMALLEST_STT_SAMPLE_RATE", "16000"))

    def health_check(self) -> bool:
        return _is_valid_api_key(os.getenv("SMALLEST_API_KEY"))

    def create(self) -> Any:
        if smallestai is None:
            raise ImportError("livekit-plugins-smallestai is not installed")
        logger.info("STT leaf -> Smallest AI (model=%s, lang=%s, rate=%s)", self.model, self.language, self.sample_rate)
        return smallestai.STT(model=self.model, language=self.language, sample_rate=self.sample_rate)


class SmallestTTSLeaf(TTSLeaf):
    name = "smallest"

    def __init__(self):
        self.model = os.getenv("SMALLEST_TTS_MODEL", "lightning_v3.1_pro")
        self.voice = os.getenv("SMALLEST_TTS_VOICE", "kareena")
        self.sample_rate = int(os.getenv("SMALLEST_TTS_SAMPLE_RATE", "16000"))
        lang = os.getenv("SMALLEST_TTS_LANGUAGE", "en")
        if lang.strip().lower() == "auto":
            lang = "en"
        self.language = lang

    def health_check(self) -> bool:
        return _is_valid_api_key(os.getenv("SMALLEST_API_KEY"))

    def create(self) -> Any:
        if smallestai is None:
            raise ImportError("livekit-plugins-smallestai is not installed")
        logger.info(
            "TTS leaf -> Smallest AI (model=%s, voice=%s, rate=%s, lang=%s)",
            self.model, self.voice, self.sample_rate, self.language,
        )
        return smallestai.TTS(
            model=self.model,
            voice_id=self.voice,
            sample_rate=self.sample_rate,
            language=self.language,
        )


# ---------------------------------------------------------------------------
# Sarvam AI Leaf Nodes
# ---------------------------------------------------------------------------

class SarvamSTTLeaf(STTLeaf):
    name = "sarvam"

    def __init__(self):
        self.model = os.getenv("SARVAM_STT_MODEL", "saaras:v3")
        self.language = os.getenv("SARVAM_STT_LANGUAGE", "unknown")
        self.mode = os.getenv("SARVAM_STT_MODE", "codemix")

    def health_check(self) -> bool:
        return bool(os.getenv("SARVAM_API_KEY"))

    def create(self) -> Any:
        if sarvam is None:
            raise ImportError("livekit-plugins-sarvam is not installed")
        logger.info(
            "STT leaf -> Sarvam AI (model=%s, lang=%s, mode=%s)",
            self.model, self.language, self.mode,
        )
        return sarvam.STT(
            language=self.language,
            model=self.model,
            mode=self.mode,
            flush_signal=True,
        )


class SarvamTTSLeaf(TTSLeaf):
    name = "sarvam"

    def __init__(self):
        self.model = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
        self.speaker = os.getenv("SARVAM_SPEAKER", "ritu")
        self.language = os.getenv("SARVAM_TTS_LANGUAGE", "en-IN")
        self.sample_rate = int(os.getenv("SARVAM_TTS_SAMPLE_RATE", "16000"))
        self.pace = float(os.getenv("SARVAM_TTS_PACE", "1.15"))
        self.temperature = float(os.getenv("SARVAM_TTS_TEMPERATURE", "0.4"))

    def health_check(self) -> bool:
        return bool(os.getenv("SARVAM_API_KEY"))

    def create(self) -> Any:
        if sarvam is None:
            raise ImportError("livekit-plugins-sarvam is not installed")
        logger.info(
            "TTS leaf -> Sarvam AI (model=%s, speaker=%s, lang=%s, rate=%s, pace=%s)",
            self.model, self.speaker, self.language, self.sample_rate, self.pace,
        )
        return sarvam.TTS(
            target_language_code=self.language,
            model=self.model,
            speaker=self.speaker,
            output_audio_codec="linear16",
            speech_sample_rate=self.sample_rate,
            min_buffer_size=50,
            max_chunk_length=120,
            pace=self.pace,
            temperature=self.temperature,
            enable_preprocessing=False,
        )


# ---------------------------------------------------------------------------
# Leaf Registry — add new providers here
# ---------------------------------------------------------------------------

STT_LEAVES: dict[str, type[STTLeaf]] = {
    "smallest": SmallestSTTLeaf,
    "sarvam": SarvamSTTLeaf,
}

TTS_LEAVES: dict[str, type[TTSLeaf]] = {
    "smallest": SmallestTTSLeaf,
    "sarvam": SarvamTTSLeaf,
}


# ---------------------------------------------------------------------------
# Aggregation Branch Nodes
# ---------------------------------------------------------------------------

class STTBranchNode:
    """Aggregation branch that resolves STT leaf: primary → fallback."""

    def __init__(
        self,
        primary_name: str = "smallest",
        fallback_name: str = "sarvam",
    ):
        self.primary_name = primary_name
        self.fallback_name = fallback_name
        self._resolved_leaf: Optional[STTLeaf] = None
        self._resolve()

    def _resolve(self) -> None:
        primary_cls = STT_LEAVES.get(self.primary_name)
        fallback_cls = STT_LEAVES.get(self.fallback_name)

        if primary_cls:
            leaf = primary_cls()
            if leaf.health_check():
                self._resolved_leaf = leaf
                logger.info(
                    "STT branch: primary leaf '%s' healthy [OK]", self.primary_name
                )
                return
            logger.warning(
                "STT branch: primary leaf '%s' failed health check, traversing to fallback",
                self.primary_name,
            )

        if fallback_cls:
            leaf = fallback_cls()
            if leaf.health_check():
                self._resolved_leaf = leaf
                logger.info(
                    "STT branch: fallback leaf '%s' healthy [OK]", self.fallback_name
                )
                return
            logger.warning(
                "STT branch: fallback leaf '%s' also failed health check",
                self.fallback_name,
            )

        raise RuntimeError(
            f"STT branch: no healthy leaf found (tried '{self.primary_name}', '{self.fallback_name}')"
        )

    @property
    def active_leaf(self) -> STTLeaf:
        assert self._resolved_leaf is not None
        return self._resolved_leaf

    def create_stt(self) -> Any:
        return self.active_leaf.create()


class TTSBranchNode:
    """Aggregation branch that resolves TTS leaf: primary → fallback."""

    def __init__(
        self,
        primary_name: str = "smallest",
        fallback_name: str = "sarvam",
    ):
        self.primary_name = primary_name
        self.fallback_name = fallback_name
        self._resolved_leaf: Optional[TTSLeaf] = None
        self._resolve()

    def _resolve(self) -> None:
        primary_cls = TTS_LEAVES.get(self.primary_name)
        fallback_cls = TTS_LEAVES.get(self.fallback_name)

        if primary_cls:
            leaf = primary_cls()
            if leaf.health_check():
                self._resolved_leaf = leaf
                logger.info(
                    "TTS branch: primary leaf '%s' healthy [OK]", self.primary_name
                )
                return
            logger.warning(
                "TTS branch: primary leaf '%s' failed health check, traversing to fallback",
                self.primary_name,
            )

        if fallback_cls:
            leaf = fallback_cls()
            if leaf.health_check():
                self._resolved_leaf = leaf
                logger.info(
                    "TTS branch: fallback leaf '%s' healthy [OK]", self.fallback_name
                )
                return
            logger.warning(
                "TTS branch: fallback leaf '%s' also failed health check",
                self.fallback_name,
            )

        raise RuntimeError(
            f"TTS branch: no healthy leaf found (tried '{self.primary_name}', '{self.fallback_name}')"
        )

    @property
    def active_leaf(self) -> TTSLeaf:
        assert self._resolved_leaf is not None
        return self._resolved_leaf

    def create_tts(self) -> Any:
        return self.active_leaf.create()
