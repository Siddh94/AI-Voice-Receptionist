"""
Fat-Tree Core Root Manager for voice agent speech providers.

Reads VOICE_TREE_PRIMARY_STT / VOICE_TREE_FALLBACK_STT (and TTS equivalents)
from env, builds the aggregation branches, and exposes get_stt() / get_tts()
for AgentSession initialization.

Topology:
  VoiceCoreManager (Core Root)
    ├── STTBranchNode (Aggregation)
    └── TTSBranchNode (Aggregation)
"""
from __future__ import annotations

import logging
import os

from tree_nodes import STTBranchNode, TTSBranchNode

logger = logging.getLogger("voice_tree.core")


class VoiceCoreManager:
    """Root of the Fat-Tree. One per worker process."""

    def __init__(self):
        # Read tree configuration from environment
        primary_stt = os.getenv("VOICE_TREE_PRIMARY_STT", "smallest")
        fallback_stt = os.getenv("VOICE_TREE_FALLBACK_STT", "sarvam")
        primary_tts = os.getenv("VOICE_TREE_PRIMARY_TTS", "smallest")
        fallback_tts = os.getenv("VOICE_TREE_FALLBACK_TTS", "sarvam")

        logger.info(
            "Fat-Tree core init: STT(%s->%s) TTS(%s->%s)",
            primary_stt, fallback_stt, primary_tts, fallback_tts,
        )

        # Build aggregation branches
        self.stt_branch = STTBranchNode(
            primary_name=primary_stt,
            fallback_name=fallback_stt,
        )
        self.tts_branch = TTSBranchNode(
            primary_name=primary_tts,
            fallback_name=fallback_tts,
        )

        logger.info(
            "Fat-Tree resolved: STT->%s, TTS->%s",
            self.stt_branch.active_leaf.name,
            self.tts_branch.active_leaf.name,
        )

    def get_stt(self):
        """Create a fresh STT instance from the resolved branch leaf."""
        return self.stt_branch.create_stt()

    def get_tts(self):
        """Create a fresh TTS instance from the resolved branch leaf."""
        return self.tts_branch.create_tts()

    @property
    def stt_provider(self) -> str:
        return self.stt_branch.active_leaf.name

    @property
    def tts_provider(self) -> str:
        return self.tts_branch.active_leaf.name

    def summary(self) -> str:
        return (
            f"Fat-Tree Core: STT={self.stt_provider}, TTS={self.tts_provider}"
        )
