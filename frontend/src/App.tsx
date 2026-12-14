import { FormEvent, useEffect, useRef, useState } from "react";
import { useVoiceAgent } from "./hooks/useVoiceAgent";

export default function App() {
  const {
    status,
    isMicMuted,
    isUserSpeaking,
    isBotSpeaking,
    audioLevel,
    transcripts,
    error,
    connect,
    disconnect,
    toggleMic,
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
            ? "Assistant is speaking..."
            : isUserSpeaking
              ? "Listening to you..."
              : isMicMuted
                ? "Microphone muted"
                : "Connected — start speaking anytime";

  return (
    <main className="app-shell">
      <header className="header">
        <div className="brand">
          <h1>ChorusAI</h1>
          <p>Real-Time Voice Agent Platform (Deepgram + Groq + Cartesia)</p>
        </div>
        <span className={`status-pill ${status}`}>{status}</span>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="voice-stage">
        <div
          className={`orb ${isBotSpeaking ? "bot-speaking" : ""} ${
            isUserSpeaking ? "user-speaking" : ""
          }`}
          style={{ transform: `scale(${orbScale})` }}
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

      <section className="transcript-box" aria-label="Live conversation">
        {transcripts.length === 0 ? (
          <div className="empty-state">
            Live transcripts will appear here once you connect and speak.
          </div>
        ) : (
          transcripts.map((item) => (
            <div key={item.id} className={`msg ${item.role}`}>
              <div className="msg-role">
                {item.role === "user" ? "You" : "Assistant"}
              </div>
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
