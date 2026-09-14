# Restaurant Voice Reception Agent (Standalone)

An autonomous, multi-tenant AI phone receptionist for restaurants. Handles incoming phone calls via SIP/LiveKit, answers guest FAQs, manages booking inquiries, and hands off reservations directly to WhatsApp.

Built with:
- **LiveKit Agents** & **WebRTC** for real-time telephony streaming and barge-in.
- **Sarvam AI** for speech-to-text (`saaras:v3`) and text-to-speech (`bulbul:v3`).
- **Google Gemini** (`gemini-2.5-flash` / `gemini-2.5-pro`) for conversational reasoning.
- **Pinecone Vector DB** for semantic FAQ retrieval with local keyword fallback.
- **FastAPI** for management endpoints, DID routing, and webhooks.
- **SQLAlchemy** with SQLite (default local) and PostgreSQL (production).

---

## Architecture Overview

```
                Guest Phone Call
                       │
                       ▼ (PSTN)
                   Plivo DID
                       │
                       ▼ (SIP Trunk)
                 LiveKit Cloud
                       │
                       ▼ (WebRTC Audio)
        ┌─────────────────────────────┐
        │     LiveKit Voice Worker    │
        │   (worker/agent.py)         │
        └──────────────┬──────────────┘
                       │
       ┌───────────────┼───────────────┐
       ▼               ▼               ▼
  Sarvam STT      Voice Brain     Sarvam TTS
 (Speech to     (Gemini + RAG +   (Text to
    Text)       Intent Parser)     Speech)
                       │
                       ▼
            ┌─────────────────────┐
            │   Storage & RAG     │
            │  SQLite / Postgres  │
            │  Pinecone FAQ Store │
            └─────────────────────┘
```

---

## Repository Structure

```
├── api/                   # FastAPI Web & Management Service
│   ├── main.py            # FastAPI entrypoint & router assembly
│   ├── schemas.py         # Request / Response Pydantic models
│   └── routes/            # DID, config, FAQs, events, chat, calls
├── brain/                 # Conversational AI & Reasoning
│   ├── agent_brain.py     # Main multi-turn reasoning engine
│   ├── intent_parser.py   # Regex & semantic extractors for dates/times/tables
│   ├── llm_client.py      # Google Gemini provider abstraction
│   ├── handoff.py         # WhatsApp handoff script generator
│   └── text_normalizer.py # Speech normalization for telephony TTS
├── worker/                # LiveKit Telephony Worker
│   ├── agent.py           # LiveKit entrypoint & SIP inbound handler
│   ├── local_llm.py       # LiveKit LLM adapter connecting directly to brain
│   ├── voice_tree_core.py # Turn-taking and TTS/STT manager
│   ├── tree_nodes.py      # Node definitions
│   └── fillers.py         # Latency masking audio fillers
├── rag/                   # Knowledge Retrieval
│   └── faq_store.py       # Pinecone vector store + local keyword fallback
├── storage/               # Standalone Database Layer
│   ├── database.py        # SQLAlchemy engine & session factory
│   ├── models.py          # Tenant configs, events, FAQs, call logs
│   └── repository.py      # Repository operations
├── integrations/          # External Integrations
│   └── swaad_pos.py       # Optional connector to Swaad POS
├── scripts/               # Seeding & utility scripts
│   ├── seed_thalassa.py   # Seeds restaurant facts & FAQs
│   └── thalassa_voice_seed.json
├── tests/                 # Automated unit tests
├── .env.example           # Environment variables template
├── Dockerfile             # Container definition
├── docker-compose.yml     # Standalone compose with Postgres
└── requirements.txt
```

---

## Quickstart

### 1. Environment Setup
```bash
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and configure your API keys:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `SARVAM_API_KEY`
- `GEMINI_API_KEY`
- `PINECONE_API_KEY` (optional, keyword search works without Pinecone)

### 2. Seed Initial Restaurant Facts
```bash
python -m scripts.seed_thalassa
```

### 3. Run Standalone Management API
```bash
uvicorn api.main:app --reload --port 8000
```
API Documentation will be available at `http://localhost:8000/docs`.

### 4. Interactive CLI Test Chat (No Phone Call Required)
```bash
python -m brain.cli_chat
```

### 5. Run LiveKit Phone Worker
```bash
python worker/agent.py dev
```
Dial your configured Plivo DID (e.g. `+918035410823`) to speak with the agent.
