import { FormEvent, useEffect, useRef, useState } from "react";
import { A2UICardList } from "./components/A2UICardList";
import { useVoiceAgent } from "./hooks/useVoiceAgent";

export default function App() {
  const {
    status,
    isMicMuted,
    isUserSpeaking,
    isBotSpeaking,
    audioLevel,
    transcripts,
    personas,
    activePersona,
    latestLatencyMs,
    sentiment,
    uiCards,
    error,
    connect,
    disconnect,
    toggleMic,
    switchPersona,
    sendUiAction,
    sendText,
  } = useVoiceAgent();

  const [textInput, setTextInput] = useState("");
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcripts]);

  const handleSendText = async (e: FormEvent) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    const value = textInput;
    setTextInput("");
    await sendText(value);
  };

  const orbScale =
    status === "ready" ? 1 + Math.min(audioLevel * 0.45, 0.35) : 1;

  const stageLabel =
    status === "disconnected"
      ? "Click Connect to start a live voice session"
      : status === "connecting"
        ? "Connecting to voice pipeline..."
        : status === "error"
          ? "Connection issue — check backend & API keys"
          : isBotSpeaking
            ? `${activePersona.name} is speaking...`
            : isUserSpeaking
              ? `${activePersona.name} is listening...`
              : isMicMuted
                ? "Microphone muted"
                : `Speaking with ${activePersona.name} (${activePersona.role})`;

  return (
    <main className="app-shell">
      <header className="header">
        <div className="brand">
          <h1>ChorusAI</h1>
          <p>Real-Time Multi-Persona Voice AI · Pipecat + FastAPI</p>
        </div>
        <div className="header-badges">
          {sentiment && (
            <span className="mood-pill" title={sentiment.tone_guidance}>
              Mood: {sentiment.label}
            </span>
          )}
          {latestLatencyMs !== null && (
            <span className="latency-pill">{latestLatencyMs} ms</span>
          )}
          <span className={`status-pill ${status}`}>{status}</span>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="persona-grid" aria-label="AI Personas">
        {personas.map((persona) => {
          const isActive = persona.id === activePersona.id;
          return (
            <button
              key={persona.id}
              type="button"
              className={`persona-card ${isActive ? "active" : ""}`}
              style={
                isActive
                  ? { borderColor: persona.accent_color }
                  : undefined
              }
              onClick={() => switchPersona(persona.id)}
              disabled={status !== "ready" || isActive}
              title={persona.specialty}
            >
              <span
                className="persona-dot"
                style={{ backgroundColor: persona.accent_color }}
              />
              <div className="persona-meta">
                <strong>{persona.name}</strong>
                <span>{persona.role}</span>
              </div>
            </button>
          );
        })}
      </section>

      <section className="voice-stage">
        <div
          className={`orb ${isBotSpeaking ? "bot-speaking" : ""} ${
            isUserSpeaking ? "user-speaking" : ""
          }`}
          style={{
            transform: `scale(${orbScale})`,
            background: `radial-gradient(circle at 35% 35%, #ffffff44, ${activePersona.accent_color} 65%, #0f172a)`,
            boxShadow: `0 0 ${isBotSpeaking || isUserSpeaking ? 44 : 28}px ${activePersona.accent_color}66`,
          }}
        />
        <p className="orb-label">{stageLabel}</p>

        <div className="controls">
          {status === "disconnected" || status === "error" ? (
            <button className="btn-primary" onClick={connect}>
              Connect Voice
            </button>
          ) : (
            <>
              <button
                className="btn-secondary"
                onClick={toggleMic}
                disabled={status !== "ready"}
              >
                {isMicMuted ? "Unmute Mic" : "Mute Mic"}
              </button>
              <button className="btn-danger" onClick={disconnect}>
                End Call
              </button>
            </>
          )}
        </div>
      </section>

      <A2UICardList
        cards={uiCards}
        disabled={status !== "ready"}
        onCardAction={sendUiAction}
      />

      <section className="transcript-box" aria-label="Live conversation">
        {transcripts.length === 0 ? (
          <div className="empty-state">
            Live transcripts will appear here. Ask to switch specialists anytime!
          </div>
        ) : (
          transcripts.map((item) => (
            <div key={item.id} className={`msg ${item.role}`}>
              {item.role !== "system" && (
                <div className="msg-role">
                  {item.role === "user" ? "You" : activePersona.name}
                </div>
              )}
              <div>{item.text}</div>
            </div>
          ))
        )}
        <div ref={transcriptEndRef} />
      </section>

      <form className="chat-input-row" onSubmit={handleSendText}>
        <input
          type="text"
          value={textInput}
          onChange={(e) => setTextInput(e.target.value)}
          placeholder="Optional: type a message while connected..."
          disabled={status !== "ready"}
        />
        <button
          type="submit"
          className="btn-primary"
          disabled={status !== "ready" || !textInput.trim()}
        >
          Send
        </button>
      </form>
    </main>
  );
}
