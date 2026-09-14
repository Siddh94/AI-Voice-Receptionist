"""SQLAlchemy models for tenant voice configurations, FAQs, events, and call logs."""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from storage.database import Base


def _uuid_str() -> str:
    return str(uuid4())


class TenantVoiceConfig(Base):
    """Per-tenant voice bot settings (DID routing, WhatsApp handoff, persona, greeting)."""

    __tablename__ = "tenant_voice_configs"

    tenant: Mapped[str] = mapped_column(String(120), primary_key=True)
    inbound_did: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    whatsapp_e164: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    language_codes: Mapped[Optional[str]] = mapped_column(String(80), default="en-IN")
    greeting: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_disclosure_line: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handoff_template: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    system_prompt_extra: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class TenantVoiceEvent(Base):
    """Upcoming events the voice agent can describe to callers."""

    __tablename__ = "tenant_voice_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    tenant: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    booking_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class TenantVoiceFaq(Base):
    """FAQ source text for semantic RAG (Pinecone) & fallback keyword search."""

    __tablename__ = "tenant_voice_faqs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    tenant: Mapped[str] = mapped_column(String(120), index=True)
    question: Mapped[str] = mapped_column(String(500))
    answer: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    pinecone_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class VoiceCallLog(Base):
    """Telephony call session history and analytics."""

    __tablename__ = "voice_call_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    tenant: Mapped[str] = mapped_column(String(120), index=True)
    caller_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    inbound_did: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, default=0)
    intent_detected: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    call_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handoff_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
