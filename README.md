# ChorusAI — Real-Time Multi-Persona Voice AI Platform

A full-stack, real-time conversational voice AI platform built with **FastAPI**, **Pipecat**, **Pydantic**, **WebSockets**, **ChromaDB**, **Tavily / DuckDuckGo Web Search**, **Docker**, and **React (TypeScript)** using streaming **Deepgram STT (`multi`)**, **Groq LLM (`openai/gpt-oss-120b`)**, and switchable TTS (**Edge TTS** free default, **Sarvam AI**, **Deepgram Aura-2**, or **Cartesia**).

## Architecture

```text
Browser Mic (React + TypeScript + Pipecat Client)
      │  16kHz PCM Audio + RTVI / A2UI Events (Protobuf over WebSocket)
      ▼
FastAPI (/ws?persona=<id>) ─► Silero VAD ─► Deepgram STT (multi) ─► Sentiment (async)
      ─► Groq LLM + RAG / Web Search / Handoff / A2UI ─► Switchable TTS (Edge / Sarvam / Deepgram / Cartesia) ─► Latency Tracker
      ▲                                                                                                     │
      └─────────────── Streamed Audio + Persona / Mood / A2UI / Latency / Rolling Subtitles ────────────────┘
```

## Personas

| Persona | Role | Specialty | Language |
| :--- | :--- | :--- | :--- |
| **Kabir** *(default)* | Laid-Back Hinglish Dost | Everyday Hinglish chat, banter, and routing to specialists | Hinglish (`hi`) |
| **Aria** | Devil's Advocate & Debate Partner | Stress-testing ideas, challenging assumptions, and sharp arguments | English (`en`) |
| **Joe** | Senior Code & AI Architect | Backend engineering, APIs, debugging, and AI architecture | English (`en`) |
| **Sam** | Fitness, Health & Mindset Coach | Workout routines, daily habits, energy, and mental clarity | English (`en`) |

## Project Structure

```text
chorusAI/
├── Dockerfile                      # Single-container build (React dist + FastAPI on :7860)
├── .dockerignore
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI server (/health, /personas, /knowledge/search, /ws + SPA serving)
│   │   ├── pipeline.py             # Pipecat pipeline + RAG/web_search/handoff/A2UI tools + IST date + sentiment
│   │   ├── tts.py                  # Switchable TTS factory (EdgeTTSService, Sarvam, Deepgram, Cartesia)
│   │   ├── web_search.py           # Live web/news search (Tavily primary, DuckDuckGo ddgs fallback)
│   │   ├── a2ui.py                 # Bidirectional Agent-to-UI (A2UI) card builder & action parser
│   │   ├── rag.py                  # Embedded ChromaDB vector store for low-latency RAG
│   │   ├── sentiment.py            # Non-blocking audio RMS + text sentiment adaptation
│   │   ├── handoff.py              # Pydantic-validated persona handoff logic
│   │   ├── personas.py             # Persona definitions & Cartesia voice/language mapping
│   │   ├── schemas.py              # Pydantic models for tools, RAG, web search, A2UI, sentiment & events
│   │   ├── latency.py              # Speech-end to first-audio latency tracker
│   │   └── config.py               # Environment configuration, CORS & key validation
│   ├── data/knowledge_base.json    # 35 curated knowledge chunks indexed into ChromaDB
│   ├── tests/                      # Automated pytest suite
│   ├── Dockerfile                  # Backend-only container image
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
└── frontend/
    ├── public/personas/            # Studio portrait avatars (kabir, aria, joe, sam)
    ├── src/
    │   ├── components/
    │   │   ├── A2UICardList.tsx    # Dismissible Info / Checklist / Steps cards
    │   │   └── VoiceBars.tsx       # Audio-reactive waveform indicator
    │   ├── hooks/useVoiceAgent.ts  # Pipecat WebSocket client hook & subtitle dedupe
    │   ├── App.tsx                 # Two-stage persona picker + live call stage + transcript side panel
    │   └── index.css
    └── package.json
```

## Setup & Run Locally

### 1. Configure Backend API Keys
Copy `backend/.env.example` to `backend/.env` and set:
- `DEEPGRAM_API_KEY` *(required — STT + optional Aura-2 TTS)*
- `GROQ_API_KEY` *(required — LLM)*
- `TTS_PROVIDER` *(default: `edge` — free, no key; options: `edge`, `sarvam`, `deepgram`, `cartesia`)*

Optional environment variables:
- `SARVAM_API_KEY` *(required only when `TTS_PROVIDER=sarvam` — ₹100 free starter credits, Indian/Hinglish voices)*
- `CARTESIA_API_KEY` *(required only when `TTS_PROVIDER=cartesia`)*
- `TAVILY_API_KEY` *(optional — when set, `web_search` uses Tavily first with synthesized answers and news topic support, falling back to DuckDuckGo `ddgs` automatically)*
- `GROQ_MODEL` *(default: `openai/gpt-oss-120b`)*
- `ALLOWED_ORIGINS` *(comma-separated CORS origins, default: `http://localhost:5173,http://127.0.0.1:5173`)*
- `HOST` / `PORT` *(defaults: `0.0.0.0` / `7860`)*
- `VITE_WS_URL` *(frontend only, e.g., `wss://your-backend.example/ws` for split deploys; auto-detected inside the single Docker container)*

### 2. Start Backend (`http://localhost:7860`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 7860 --reload
```

### 3. Start Frontend (`http://localhost:5173`)
```powershell
cd frontend
npm install
npm run dev
```

### 4. Run Tests & Build
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
npm run build
```

## Deploy with Docker (Single Container, Port `7860`)

The root `Dockerfile` builds the React frontend, pre-caches ChromaDB's ONNX model, and serves both the UI and WebSocket API on port `7860`:

```powershell
docker build -t chorusai .
docker run -p 7860:7860 --env-file backend/.env chorusai
```

### Hugging Face Spaces (Docker SDK)
> **Note:** Creating new Docker Spaces on Hugging Face requires **HF PRO** (or a Team/Enterprise plan). If you want a free host instead, deploy the same root `Dockerfile` on **Render**, **Koyeb**, or **Google Cloud Run**.

1. Create a new Space with **SDK: Docker** and add this YAML header at the top of the Space's `README.md`:
   ```yaml
   ---
   title: ChorusAI
   sdk: docker
   app_port: 7860
   ---
   ```
2. Push this repository (root `Dockerfile`, `.dockerignore`, `backend/`, `frontend/`). Never commit `backend/.env`.
3. In **Settings → Variables and secrets**, add:
   - `DEEPGRAM_API_KEY`
   - `GROQ_API_KEY`
   - `TTS_PROVIDER=edge` *(or `sarvam` / `deepgram` / `cartesia` with its matching API key)*
   - *(Optional)* `TAVILY_API_KEY`
   - *(Optional)* `GROQ_MODEL=openai/gpt-oss-120b`
4. Open the Space URL once built — `useVoiceAgent.ts` automatically connects to `wss://<your-space-host>/ws`.

### Split Deployment (Frontend on Vercel/Netlify + Backend on Render/Cloud Run)
- Deploy `backend/Dockerfile` as a web service on port `7860`, setting `ALLOWED_ORIGINS` to your frontend domain (e.g., `https://chorusai.vercel.app`) plus your API keys.
- Deploy `frontend/` on Vercel/Netlify with `VITE_WS_URL=wss://<your-backend-host>/ws`.

> **Tip:** On cloud IPs, free DuckDuckGo (`ddgs`) searches may occasionally be rate-limited; consider adding a dedicated search API key if you need high-volume live lookups.
