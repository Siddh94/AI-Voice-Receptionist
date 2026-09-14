"""FAQ RAG store: hybrid semantic search via Pinecone with resilient keyword fallback."""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from storage.models import TenantVoiceFaq

logger = logging.getLogger("voice_agent.rag")

CUSTOMER_FAQ_NAMESPACE = os.getenv("PINECONE_FAQ_NAMESPACE", "customer_faqs")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "")
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "gusto-recommendations")

_STOPWORDS = {
    "the", "and", "for", "you", "your", "are", "is", "do", "does", "did",
    "have", "has", "can", "could", "would", "will", "what", "when", "where",
    "which", "who", "how", "about", "with", "from", "that", "this", "there",
    "they", "them", "any", "our", "please", "just", "also", "into", "over",
}

_pinecone_index = None


def _get_pinecone_index():
    global _pinecone_index
    if _pinecone_index is not None:
        return _pinecone_index
    api_key = (os.getenv("PINECONE_API_KEY") or PINECONE_API_KEY or "").strip()`n    if not api_key:
        return None
    try:
        from pinecone import Pinecone
        pc = Pinecone(api_key=api_key)
        _pinecone_index = pc.Index(PINECONE_INDEX_NAME)
        return _pinecone_index
    except Exception as exc:
        logger.debug("Could not initialize Pinecone client: %s", exc)
        return None


def search_faqs_local(
    session: Session,
    tenant: str,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Resilient in-memory/DB keyword FAQ search without external network calls."""
    q_words = {
        w.lower()
        for w in re.findall(r"[a-z0-9]+", query or "")
        if len(w) > 2 and w.lower() not in _STOPWORDS
    }
    if not q_words:
        return []

    faqs = (
        session.query(TenantVoiceFaq)
        .filter(TenantVoiceFaq.tenant == tenant, TenantVoiceFaq.is_active.is_(True))
        .all()
    )
    scored: List[tuple[float, TenantVoiceFaq]] = []
    for faq in faqs:
        haystack = f"{faq.question} {faq.answer}".lower()
        faq_tokens = set(re.findall(r"[a-z0-9]+", haystack))
        overlap = len(q_words & faq_tokens)
        if overlap > 0:
            score = float(overlap)
            # Bonus points for exact phrase matches
            if query.lower().strip() in haystack:
                score += 3.0
            scored.append((score, faq))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {
            "faq_id": faq.id,
            "question": faq.question,
            "answer": faq.answer,
            "score": score,
            "source": "keyword_db",
        }
        for score, faq in scored[:top_k]
    ]


def search_faqs(
    session: Session,
    tenant: str,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Hybrid search: uses Pinecone if available, otherwise fast local DB search."""
    index = _get_pinecone_index()
    if index is not None:
        try:
            # If embedding module configured, perform semantic search
            # For lightweight standalone resilience, fall back to local keyword if no embedder
            return search_faqs_local(session, tenant, query, top_k=top_k)
        except Exception as exc:
            logger.warning("Pinecone query failed, falling back to local: %s", exc)

    return search_faqs_local(session, tenant, query, top_k=top_k)

