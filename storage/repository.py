"""Data access repositories for the standalone voice agent."""
from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session

from storage.models import TenantVoiceConfig, TenantVoiceEvent, TenantVoiceFaq, VoiceCallLog


class VoiceConfigRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, tenant: str) -> Optional[TenantVoiceConfig]:
        return self.session.get(TenantVoiceConfig, tenant)

    def get_by_did(self, inbound_did: str) -> Optional[TenantVoiceConfig]:
        normalized = "".join(c for c in (inbound_did or "") if c.isdigit() or c == "+")
        if not normalized:
            return None
        rows = self.session.query(TenantVoiceConfig).filter(
            TenantVoiceConfig.inbound_did.isnot(None)
        ).all()
        for row in rows:
            row_norm = "".join(c for c in (row.inbound_did or "") if c.isdigit() or c == "+")
            if row_norm and (row_norm == normalized or row_norm.endswith(normalized[-10:])):
                return row
        return None

    def upsert(self, tenant: str, **fields) -> TenantVoiceConfig:
        row = self.get(tenant)
        if row is None:
            row = TenantVoiceConfig(tenant=tenant)
            self.session.add(row)
        for key, value in fields.items():
            if value is not None or key in fields:
                setattr(row, key, value)
        row.updated_at = datetime.utcnow()
        return row

    def list_all(self) -> List[TenantVoiceConfig]:
        return self.session.query(TenantVoiceConfig).all()


class VoiceEventRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_by_tenant(
        self,
        tenant: str,
        upcoming_only: bool = False,
        active_only: bool = True,
    ) -> List[TenantVoiceEvent]:
        q = self.session.query(TenantVoiceEvent).filter(TenantVoiceEvent.tenant == tenant)
        if active_only:
            q = q.filter(TenantVoiceEvent.is_active.is_(True))
        if upcoming_only:
            now = datetime.utcnow()
            q = q.filter(
                (TenantVoiceEvent.starts_at.is_(None))
                | (TenantVoiceEvent.starts_at >= now)
                | (
                    (TenantVoiceEvent.ends_at.isnot(None))
                    & (TenantVoiceEvent.ends_at >= now)
                )
            )
        return q.order_by(TenantVoiceEvent.starts_at.asc()).all()

    def get(self, event_id: str) -> Optional[TenantVoiceEvent]:
        return self.session.get(TenantVoiceEvent, event_id)

    def create(self, **fields) -> TenantVoiceEvent:
        event = TenantVoiceEvent(**fields)
        self.session.add(event)
        return event

    def delete(self, event: TenantVoiceEvent) -> None:
        self.session.delete(event)


class VoiceFaqRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_by_tenant(self, tenant: str, active_only: bool = True) -> List[TenantVoiceFaq]:
        q = self.session.query(TenantVoiceFaq).filter(TenantVoiceFaq.tenant == tenant)
        if active_only:
            q = q.filter(TenantVoiceFaq.is_active.is_(True))
        return q.order_by(TenantVoiceFaq.created_at.desc()).all()

    def get(self, faq_id: str) -> Optional[TenantVoiceFaq]:
        return self.session.get(TenantVoiceFaq, faq_id)

    def create(self, **fields) -> TenantVoiceFaq:
        faq = TenantVoiceFaq(**fields)
        self.session.add(faq)
        return faq

    def delete(self, faq: TenantVoiceFaq) -> None:
        self.session.delete(faq)


class VoiceCallLogRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(self, **fields) -> VoiceCallLog:
        log = VoiceCallLog(**fields)
        self.session.add(log)
        return log

    def list_by_tenant(self, tenant: str, limit: int = 50) -> List[VoiceCallLog]:
        return (
            self.session.query(VoiceCallLog)
            .filter(VoiceCallLog.tenant == tenant)
            .order_by(VoiceCallLog.created_at.desc())
            .limit(limit)
            .all()
        )

    def get(self, call_id: str) -> Optional[VoiceCallLog]:
        return self.session.get(VoiceCallLog, call_id)
