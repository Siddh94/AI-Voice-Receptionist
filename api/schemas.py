"""Pydantic schemas for the voice agent management API."""
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


class VoiceConfigUpdateRequest(BaseModel):
    inbound_did: Optional[str] = None
    whatsapp_e164: Optional[str] = None
    language_codes: Optional[str] = None
    greeting: Optional[str] = None
    ai_disclosure_line: Optional[str] = None
    handoff_template: Optional[str] = None
    display_name: Optional[str] = None
    system_prompt_extra: Optional[str] = None


class CreateVoiceEventRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=8000)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    booking_notes: Optional[str] = None
    is_active: bool = True


class UpdateVoiceEventRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=8000)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    booking_notes: Optional[str] = None
    is_active: Optional[bool] = None


class CreateVoiceFaqRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=8000)
    is_active: bool = True


class UpdateVoiceFaqRequest(BaseModel):
    question: Optional[str] = Field(None, min_length=1, max_length=500)
    answer: Optional[str] = Field(None, min_length=1, max_length=8000)
    is_active: Optional[bool] = None


class VoiceChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: Optional[List[dict]] = None


class WhatsAppHandoffRequest(BaseModel):
    summary: str = Field(..., min_length=1, max_length=2000)
    guest_phone: Optional[str] = None
    guest_name: Optional[str] = None
