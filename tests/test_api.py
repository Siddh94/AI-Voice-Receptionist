import pytest
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.main import app
from storage.database import Base, get_db

# Use shared in-memory SQLite with StaticPool so all connections share tables
test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
Base.metadata.create_all(bind=test_engine)
TestingSessionLocal = sessionmaker(bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.mark.anyio
async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "voice-reception-agent"}


@pytest.mark.anyio
async def test_config_crud(client):
    # Update config
    put_resp = await client.put(
        "/api/tenants/test_restaurant/voice/config",
        json={
            "display_name": "Test Bistro",
            "inbound_did": "+918035410999",
            "whatsapp_e164": "+919876543210",
            "greeting": "Welcome to Test Bistro.",
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["data"]["display_name"] == "Test Bistro"

    # Get config
    get_resp = await client.get("/api/tenants/test_restaurant/voice/config")
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["inbound_did"] == "+918035410999"

    # Resolve DID
    did_resp = await client.get("/api/voice/resolve-did?did=+918035410999")
    assert did_resp.status_code == 200
    assert did_resp.json()["data"]["tenant"] == "test_restaurant"


@pytest.mark.anyio
async def test_voice_chat_api(client):
    chat_resp = await client.post(
        "/api/tenants/test_restaurant/voice/chat",
        json={"message": "ok"},
    )
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert data["success"] is True
    assert "reply" in data
