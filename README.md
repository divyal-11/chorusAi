# ChorusAI — Real-Time Multi-Persona Voice AI Platform

A full-stack, real-time conversational voice AI platform built with **FastAPI**, **Pipecat**, **LangGraph**, **Pydantic**, **WebSockets**, and **React (TypeScript)** using streaming **Deepgram STT**, **Groq LLM**, and **Cartesia TTS**.

## Architecture

```text
Browser Mic (React + TypeScript + Pipecat Client)
      │  16kHz PCM Audio + RTVI Events (Protobuf over WebSocket)
      ▼
FastAPI (/ws) ─► Silero VAD ─► Deepgram STT ─► Groq LLM + LangGraph Handoff ─► Cartesia TTS ─► Latency Tracker
      ▲                                                                                                │
      └──────────────────── Streamed Audio + Persona/Latency Events + Transcripts ─────────────────────┘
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
│   │   ├── main.py         # FastAPI server (/health, /personas, /ws)
│   │   ├── pipeline.py     # Pipecat voice pipeline + live voice/UI handoff
│   │   ├── agent_graph.py  # LangGraph StateGraph for persona routing
│   │   ├── personas.py     # Persona definitions & Cartesia voice mapping
│   │   ├── schemas.py      # Pydantic models for tools, events, and configs
│   │   ├── latency.py      # Speech-end to first-audio latency tracker
│   │   └── config.py       # Environment configuration & key validation
│   ├── tests/              # pytest test suite
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── hooks/useVoiceAgent.ts  # Pipecat WebSocket client hook
    │   ├── App.tsx                 # Persona selector, voice orb & transcript UI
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
