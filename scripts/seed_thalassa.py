"""Seed script to populate Thalassa voice config, events, and FAQs in the standalone database."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from storage.database import SessionLocal, init_db
from storage.repository import VoiceConfigRepository, VoiceEventRepository, VoiceFaqRepository


def main() -> int:
    init_db()
    seed_path = _HERE / "thalassa_voice_seed.json"
    if not seed_path.exists():
        print(f"Seed file not found: {seed_path}")
        return 1

    data = json.loads(seed_path.read_text(encoding="utf-8"))
    tenant = data.get("tenant_key", "thalassa_goa")

    session = SessionLocal()
    try:
        cfg_in = data.get("tenant_voice_config", {})
        VoiceConfigRepository(session).upsert(
            tenant,
            display_name=cfg_in.get("display_name") or cfg_in.get("official_name", "Thalassa Siolim"),
            whatsapp_e164=cfg_in.get("whatsapp_e164") or cfg_in.get("whatsapp_number", "+917447441771"),
            inbound_did=cfg_in.get("inbound_did", "+918035410823"),
            language_codes=cfg_in.get("language_codes", "en-IN"),
            greeting=cfg_in.get("greeting"),
            ai_disclosure_line=cfg_in.get("ai_disclosure_line"),
            handoff_template=cfg_in.get("handoff_template", "Hi"),
        )
        print(f"[OK] Config upserted for tenant: {tenant}")

        # Seed events
        ev_repo = VoiceEventRepository(session)
        events_seeded = 0
        events_list = data.get("tenant_voice_events") or data.get("events") or []
        for ev in events_list:
            ev_repo.create(
                tenant=tenant,
                title=ev.get("title", "Live Performance"),
                description=ev.get("description", ""),
                booking_notes=ev.get("booking_notes", ""),
                is_active=ev.get("is_active", True),
            )
            events_seeded += 1
        print(f"[OK] Seeded {events_seeded} events")

        # Seed FAQs
        faq_repo = VoiceFaqRepository(session)
        faqs_seeded = 0
        faqs_list = data.get("tenant_voice_faq") or data.get("faqs") or []
        for faq in faqs_list:
            faq_repo.create(
                tenant=tenant,
                question=faq.get("question", "").strip(),
                answer=faq.get("answer", "").strip(),
                is_active=True,
            )
            faqs_seeded += 1
        print(f"[OK] Seeded {faqs_seeded} FAQs into standalone DB")

        session.commit()
        print("\n[SUCCESS] Seeding successfully completed!")
        return 0
    except Exception as exc:
        session.rollback()
        print(f"[ERROR] Seeding failed: {exc}")
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
