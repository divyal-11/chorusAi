# ChorusAI — Real-Time Multi-Persona Voice AI Platform

A full-stack, real-time conversational voice AI platform built with **FastAPI**, **Pipecat**, **Pydantic**, **WebSockets**, **ChromaDB**, **Docker**, and **React (TypeScript)** using streaming **Deepgram STT**, **Groq LLM**, and **Cartesia TTS**.

## Architecture

```text
Browser Mic (React + TypeScript + Pipecat Client)
      │  16kHz PCM Audio + RTVI / A2UI Events (Protobuf over WebSocket)
      ▼
FastAPI (/ws) ─► Silero VAD ─► Deepgram STT ─► Sentiment (async) ─► Groq LLM + RAG / Handoff / A2UI ─► Cartesia TTS ─► Latency Tracker
      ▲                                                                                                                       │
      └────────────────────────── Streamed Audio + Persona/Mood/A2UI/Latency Events + Transcripts ────────────────────────────┘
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
│   │   ├── pipeline.py   # Pipecat pipeline + RAG/handoff/A2UI tools + sentiment
│   │   ├── a2ui.py       # Bidirectional Agent-to-UI (A2UI) card builder & action parser
│   │   ├── rag.py        # Embedded ChromaDB vector store for low-latency RAG
│   │   ├── sentiment.py  # Non-blocking audio RMS + text sentiment adaptation
│   │   ├── handoff.py    # Pydantic-validated persona handoff logic
│   │   ├── personas.py   # Persona definitions & Cartesia voice mapping
│   │   ├── schemas.py    # Pydantic models for tools, RAG, A2UI, sentiment & events
│   │   ├── latency.py    # Speech-end to first-audio latency tracker
│   │   └── config.py     # Environment configuration & key validation
│   ├── data/
│   │   └── knowledge_base.json
│   ├── tests/            # Automated pytest suite
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/A2UICardList.tsx  # Interactive Info / Checklist / Steps cards
    │   ├── hooks/useVoiceAgent.ts       # Pipecat WebSocket client hook
    │   ├── App.tsx                      # Persona selector, mood/latency pills, voice orb & transcript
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

Or run the backend with Docker:
```powershell
cd backend
docker build -t chorusai-backend .
docker run -p 7860:7860 --env-file .env chorusai-backend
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
