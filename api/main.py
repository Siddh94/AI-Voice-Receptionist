from dotenv import load_dotenv
load_dotenv()
"""Standalone Voice Agent REST API server."""
from datetime import datetime
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from api.schemas import (
    CreateVoiceEventRequest,
    CreateVoiceFaqRequest,
    UpdateVoiceEventRequest,
    UpdateVoiceFaqRequest,
    VoiceChatRequest,
    VoiceConfigUpdateRequest,
    WhatsAppHandoffRequest,
)
from brain.agent_brain import VoiceAgentBrain
from brain.handoff import build_handoff_spoken, normalize_e164
from rag.faq_store import search_faqs
from storage.database import get_db, init_db
from storage.repository import (
    VoiceCallLogRepository,
    VoiceConfigRepository,
    VoiceEventRepository,
    VoiceFaqRepository,
)

app = FastAPI(
    title="Standalone Voice Reception Agent API",
    description="Dedicated microservice for AI restaurant phone reception, FAQ RAG, and WhatsApp handoff.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "healthy", "service": "voice-reception-agent"}


# â”€â”€ DID Routing â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/voice/resolve-did")
def resolve_voice_did(did: str = Query(..., min_length=5), db: Session = Depends(get_db)):
    """Map inbound DID to tenant and upcoming events."""
    repo = VoiceConfigRepository(db)
    cfg = repo.get_by_did(did)
    if not cfg:
        raise HTTPException(status_code=404, detail="No tenant mapped to this DID")

    events = VoiceEventRepository(db).list_by_tenant(cfg.tenant, upcoming_only=True)
    return {
        "success": True,
        "data": {
            "tenant": cfg.tenant,
            "config": {
                "tenant": cfg.tenant,
                "display_name": cfg.display_name,
                "inbound_did": cfg.inbound_did,
                "whatsapp_e164": cfg.whatsapp_e164,
                "greeting": cfg.greeting,
            },
            "events": [
                {
                    "id": e.id,
                    "title": e.title,
                    "description": e.description,
                    "starts_at": str(e.starts_at) if e.starts_at else None,
                }
                for e in events
            ],
        },
    }


# â”€â”€ Tenant Configuration â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/tenants/{tenant}/voice/config")
def get_voice_config(tenant: str, db: Session = Depends(get_db)):
    row = VoiceConfigRepository(db).get(tenant)
    if not row:
        return {"success": True, "data": {"tenant": tenant}}
    return {
        "success": True,
        "data": {
            "tenant": row.tenant,
            "display_name": row.display_name,
            "inbound_did": row.inbound_did,
            "whatsapp_e164": row.whatsapp_e164,
            "greeting": row.greeting,
            "language_codes": row.language_codes,
            "handoff_template": row.handoff_template,
            "system_prompt_extra": row.system_prompt_extra,
            "updated_at": str(row.updated_at) if row.updated_at else None,
        },
    }


@app.put("/api/tenants/{tenant}/voice/config")
def update_voice_config(
    tenant: str,
    request: VoiceConfigUpdateRequest,
    db: Session = Depends(get_db),
):
    repo = VoiceConfigRepository(db)
    fields = request.model_dump(exclude_unset=True)
    if "whatsapp_e164" in fields and fields["whatsapp_e164"]:
        fields["whatsapp_e164"] = normalize_e164(fields["whatsapp_e164"])
    row = repo.upsert(tenant, **fields)
    db.commit()
    db.refresh(row)
    return {
        "success": True,
        "data": {
            "tenant": row.tenant,
            "display_name": row.display_name,
            "inbound_did": row.inbound_did,
            "whatsapp_e164": row.whatsapp_e164,
            "greeting": row.greeting,
        },
    }


@app.get("/api/tenants/{tenant}/voice/pack")
def get_voice_pack(tenant: str, db: Session = Depends(get_db)):
    cfg = VoiceConfigRepository(db).get(tenant)
    events = VoiceEventRepository(db).list_by_tenant(tenant, upcoming_only=True)
    return {
        "success": True,
        "data": {
            "tenant": tenant,
            "config": {
                "tenant": tenant,
                "display_name": cfg.display_name if cfg else tenant,
                "whatsapp_e164": cfg.whatsapp_e164 if cfg else None,
                "greeting": cfg.greeting if cfg else None,
            },
            "events": [
                {
                    "id": e.id,
                    "title": e.title,
                    "description": e.description,
                    "starts_at": str(e.starts_at) if e.starts_at else None,
                }
                for e in events
            ],
        },
    }


# â”€â”€ Events Management â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/tenants/{tenant}/voice/events")
def list_voice_events(
    tenant: str,
    upcoming_only: bool = False,
    db: Session = Depends(get_db),
):
    events = VoiceEventRepository(db).list_by_tenant(tenant, upcoming_only=upcoming_only)
    return {
        "success": True,
        "data": [
            {
                "id": e.id,
                "tenant": e.tenant,
                "title": e.title,
                "description": e.description,
                "starts_at": str(e.starts_at) if e.starts_at else None,
                "ends_at": str(e.ends_at) if e.ends_at else None,
                "is_active": e.is_active,
            }
            for e in events
        ],
    }


@app.post("/api/tenants/{tenant}/voice/events")
def create_voice_event(
    tenant: str,
    request: CreateVoiceEventRequest,
    db: Session = Depends(get_db),
):
    event = VoiceEventRepository(db).create(
        tenant=tenant,
        title=request.title.strip(),
        description=request.description.strip(),
        starts_at=request.starts_at,
        ends_at=request.ends_at,
        booking_notes=request.booking_notes,
        is_active=request.is_active,
    )
    db.commit()
    db.refresh(event)
    return {"success": True, "data": {"id": event.id, "title": event.title}}


@app.delete("/api/tenants/{tenant}/voice/events/{event_id}")
def delete_voice_event(tenant: str, event_id: str, db: Session = Depends(get_db)):
    repo = VoiceEventRepository(db)
    event = repo.get(event_id)
    if not event or event.tenant != tenant:
        raise HTTPException(status_code=404, detail="Event not found")
    repo.delete(event)
    db.commit()
    return {"success": True}


# â”€â”€ FAQs & RAG â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/tenants/{tenant}/voice/faqs")
def list_voice_faqs(tenant: str, db: Session = Depends(get_db)):
    faqs = VoiceFaqRepository(db).list_by_tenant(tenant)
    return {
        "success": True,
        "data": [
            {
                "id": f.id,
                "question": f.question,
                "answer": f.answer,
                "is_active": f.is_active,
            }
            for f in faqs
        ],
    }


@app.post("/api/tenants/{tenant}/voice/faqs")
def create_voice_faq(
    tenant: str,
    request: CreateVoiceFaqRequest,
    db: Session = Depends(get_db),
):
    faq = VoiceFaqRepository(db).create(
        tenant=tenant,
        question=request.question.strip(),
        answer=request.answer.strip(),
        is_active=request.is_active,
    )
    db.commit()
    db.refresh(faq)
    return {"success": True, "data": {"id": faq.id, "question": faq.question}}


@app.delete("/api/tenants/{tenant}/voice/faqs/{faq_id}")
def delete_voice_faq(tenant: str, faq_id: str, db: Session = Depends(get_db)):
    repo = VoiceFaqRepository(db)
    faq = repo.get(faq_id)
    if not faq or faq.tenant != tenant:
        raise HTTPException(status_code=404, detail="FAQ not found")
    repo.delete(faq)
    db.commit()
    return {"success": True}


@app.get("/api/tenants/{tenant}/voice/faqs/search")
def search_voice_faqs(
    tenant: str,
    q: str = Query(..., min_length=1),
    top_k: int = Query(5, ge=1, le=10),
    db: Session = Depends(get_db),
):
    hits = search_faqs(db, tenant, q.strip(), top_k=top_k)
    return {"success": True, "data": hits}


# â”€â”€ Direct Text Chat (Webhooks / Text Testing) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.post("/api/tenants/{tenant}/voice/chat")
def voice_chat(
    tenant: str,
    request: VoiceChatRequest,
    db: Session = Depends(get_db),
):
    brain = VoiceAgentBrain(tenant=tenant)
    return brain.chat_turn(request.message, history=request.history, db_session=db)


# â”€â”€ WhatsApp Handoff â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.post("/api/tenants/{tenant}/voice/handoff/whatsapp")
def voice_whatsapp_handoff(
    tenant: str,
    request: WhatsAppHandoffRequest,
    db: Session = Depends(get_db),
):
    data = build_handoff_spoken(db, tenant, summary=request.summary)
    if not data.get("whatsapp_e164"):
        raise HTTPException(status_code=400, detail="WhatsApp number not configured for this tenant")
    data["guest_phone"] = request.guest_phone
    return {"success": True, "data": data}


# â”€â”€ Call Logs & Transcripts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@app.get("/api/tenants/{tenant}/voice/calls")
def list_call_logs(
    tenant: str,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    logs = VoiceCallLogRepository(db).list_by_tenant(tenant, limit=limit)
    return {
        "success": True,
        "data": [
            {
                "id": log.id,
                "caller_phone": log.caller_phone,
                "duration_seconds": log.duration_seconds,
                "intent_detected": log.intent_detected,
                "call_summary": log.call_summary,
                "created_at": str(log.created_at),
            }
            for log in logs
        ],
    }

