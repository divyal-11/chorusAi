# ChorusAI — Real-Time Multi-Persona Voice AI Platform

A full-stack, real-time conversational voice AI platform built with **FastAPI**, **Pipecat**, **WebSockets**, and **React (TypeScript)** using streaming **Deepgram STT**, **Groq LLM**, and **Cartesia TTS**.

## Architecture

```text
Browser Mic (React + TypeScript + Pipecat Client)
      │  16kHz PCM Audio + RTVI Events (Protobuf over WebSocket)
      ▼
FastAPI (/ws) ─► Silero VAD ─► Deepgram STT ─► Groq LLM ─► Cartesia TTS
      ▲                                                         │
      └────────────── Streamed Audio + Live Transcripts ────────┘
```

## Project Structure

```text
chorusAi/
├── backend/
│   ├── app/
│   │   ├── main.py       # FastAPI server (/health, /ws)
│   │   ├── pipeline.py   # Pipecat async streaming pipeline
│   │   └── config.py     # Environment configuration & key validation
│   ├── .env.example
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── hooks/useVoiceAgent.ts  # Pipecat WebSocket client hook
    │   ├── App.tsx                 # Voice orb, controls & live transcript UI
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

Open `http://localhost:5173`, click **Connect Voice**, grant microphone access, and start talking.
