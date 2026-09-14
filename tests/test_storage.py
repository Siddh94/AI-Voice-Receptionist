import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from storage.database import Base
from storage.repository import (
    VoiceCallLogRepository,
    VoiceConfigRepository,
    VoiceEventRepository,
    VoiceFaqRepository,
)


@pytest.fixture
def test_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_voice_config_repository(test_db):
    repo = VoiceConfigRepository(test_db)
    cfg = repo.upsert(
        "thalassa_goa",
        display_name="Thalassa Siolim",
        inbound_did="+918035410823",
        whatsapp_e164="+917447441771",
    )
    test_db.commit()

    retrieved = repo.get("thalassa_goa")
    assert retrieved is not None
    assert retrieved.display_name == "Thalassa Siolim"

    by_did = repo.get_by_did("+918035410823")
    assert by_did is not None
    assert by_did.tenant == "thalassa_goa"


def test_voice_faq_repository(test_db):
    repo = VoiceFaqRepository(test_db)
    faq = repo.create(
        tenant="thalassa_goa",
        question="What is the dress code?",
        answer="Smart casual dress code.",
    )
    test_db.commit()

    faqs = repo.list_by_tenant("thalassa_goa")
    assert len(faqs) == 1
    assert faqs[0].question == "What is the dress code?"


def test_voice_call_log_repository(test_db):
    repo = VoiceCallLogRepository(test_db)
    log = repo.create(
        tenant="thalassa_goa",
        caller_phone="+919876543210",
        duration_seconds=45,
        call_summary="Inquired about live show timings",
    )
    test_db.commit()

    logs = repo.list_by_tenant("thalassa_goa")
    assert len(logs) == 1
    assert logs[0].caller_phone == "+919876543210"
