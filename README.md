# ChorusAI — Real-Time Multi-Persona Voice AI Platform

A full-stack, real-time conversational voice AI platform built with **FastAPI**, **Pipecat**, **Pydantic**, **WebSockets**, **ChromaDB**, and **React (TypeScript)** using streaming **Deepgram STT**, **Groq LLM**, and **Cartesia TTS**.

## Architecture

```text
Browser Mic (React + TypeScript + Pipecat Client)
      │  16kHz PCM Audio + RTVI Events (Protobuf over WebSocket)
      ▼
FastAPI (/ws) ─► Silero VAD ─► Deepgram STT ─► Sentiment (async) ─► Groq LLM + ChromaDB RAG / Handoff ─► Cartesia TTS ─► Latency Tracker
      ▲                                                                                                                       │
      └────────────────────────── Streamed Audio + Persona/Mood/Latency Events + Transcripts ─────────────────────────────────┘
```

## Personas

| Persona | Role | Specialty |
| :--- | :--- | :--- |
| **Nova** | General Coordinator | Everyday questions and routing to specialists |
| **Atlas** | Systems & Code Architect | Backend engineering, APIs, debugging, and AI architecture |
| **Sage** | Career & Interview Coach | Mock interviews, resume storytelling, and communication |
| **Spark** | Creative & Study Guide | Analogies, brainstorming, and simplifying complex concepts |

## Project Structure

```text
chorusAi/
├── backend/
│   ├── app/
│   │   ├── main.py       # FastAPI server (/health, /personas, /knowledge/search, /ws)
│   │   ├── pipeline.py   # Pipecat pipeline + RAG/handoff tools + sentiment wiring
│   │   ├── rag.py        # Embedded ChromaDB vector store for low-latency RAG
│   │   ├── sentiment.py  # Non-blocking audio RMS + text sentiment adaptation
│   │   ├── handoff.py    # Pydantic-validated persona handoff logic
│   │   ├── personas.py   # Persona definitions & Cartesia voice mapping
│   │   ├── schemas.py    # Pydantic models for tools, RAG, sentiment, and events
│   │   ├── latency.py    # Speech-end to first-audio latency tracker
│   │   └── config.py     # Environment configuration & key validation
│   ├── data/
│   │   └── knowledge_base.json
│   ├── tests/            # 29 pytest tests
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── hooks/useVoiceAgent.ts  # Pipecat WebSocket client hook
    │   ├── App.tsx                 # Persona selector, mood/latency pills, voice orb & transcript
    │   └── index.css
    └── package.json
```

## Setup & Run Locally

### 1. Configure Backend API Keys
Copy `backend/.env.example` to `backend/.env` and set:
- `DEEPGRAM_API_KEY`
- `GROQ_API_KEY`
- `CARTESIA_API_KEY`

### 2. Start Backend (`http://localhost:7860`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 7860 --reload
```

### 3. Start Frontend (`http://localhost:5173`)
```powershell
cd frontend
npm install
npm run dev
```

### 4. Run Backend Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
