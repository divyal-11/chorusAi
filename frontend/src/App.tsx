import React, { FormEvent, useEffect, useRef, useState } from "react";
import { A2UICardList } from "./components/A2UICardList";
import { VoiceBars } from "./components/VoiceBars";
import { useVoiceAgent } from "./hooks/useVoiceAgent";

function formatTimer(totalSeconds: number): string {
  const mins = Math.floor(totalSeconds / 60)
    .toString()
    .padStart(2, "0");
  const secs = (totalSeconds % 60).toString().padStart(2, "0");
  return `${mins}:${secs}`;
}

function avatarPath(personaId: string): string {
  return `/personas/${personaId}.jpg`;
}

export default function App() {
  const {
    status,
    isMicMuted,
    isUserSpeaking,
    isBotSpeaking,
    isBotThinking,
    handoffNotice,
    audioLevel,
    liveSubtitle,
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
    dismissUiCard,
    dismissError,
    sendText,
  } = useVoiceAgent();

  const [selectedId, setSelectedId] = useState("kabir");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [textInput, setTextInput] = useState("");
  const [copiedTranscript, setCopiedTranscript] = useState(false);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);
  const controlBarRef = useRef<HTMLElement | null>(null);

  const inCall = status === "connecting" || status === "ready";

  useEffect(() => {
    if (status === "ready") {
      setSelectedId(activePersona.id);
    }
  }, [activePersona.id, status]);

  useEffect(() => {
    if (!inCall) {
      setElapsedSeconds(0);
      setDrawerOpen(false);
      setSwitcherOpen(false);
      return;
    }
    const id = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [inCall]);

  useEffect(() => {
    if (drawerOpen) {
      transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [transcripts, drawerOpen]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.isContentEditable;

      if (e.key === "Escape") {
        setDrawerOpen(false);
        setSwitcherOpen(false);
      } else if (
        inCall &&
        status === "ready" &&
        !typing &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        (e.key === "m" || e.key === "M")
      ) {
        toggleMic();
      } else if (!inCall && !typing && personas.length > 0) {
        const idx = personas.findIndex((p) => p.id === selectedId);
        if (idx === -1) return;
        if (e.key === "ArrowRight") {
          setSelectedId(personas[(idx + 1) % personas.length].id);
        } else if (e.key === "ArrowLeft") {
          setSelectedId(
            personas[(idx - 1 + personas.length) % personas.length].id
          );
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [inCall, personas, selectedId, status, toggleMic]);

  useEffect(() => {
    if (!switcherOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (
        controlBarRef.current &&
        !controlBarRef.current.contains(e.target as Node)
      ) {
        setSwitcherOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [switcherOpen]);

  const handleStepPersona = (dir: -1 | 1) => {
    if (personas.length === 0) return;
    const idx = Math.max(
      0,
      personas.findIndex((p) => p.id === selectedId)
    );
    setSelectedId(
      personas[(idx + dir + personas.length) % personas.length].id
    );
  };

  const handleBegin = () => {
    void connect(selectedId);
  };

  const handleSendText = async (e: FormEvent) => {
    e.preventDefault();
    if (!textInput.trim()) return;
    const value = textInput;
    setTextInput("");
    await sendText(value);
  };

  const handleMidCallSwitch = (personaId: string) => {
    switchPersona(personaId);
    setSwitcherOpen(false);
  };

  const handleCopyTranscript = async () => {
    if (transcripts.length === 0) return;
    const formatted = transcripts
      .map((item) => {
        if (item.role === "system") return `[${item.text}]`;
        const who =
          item.role === "user" ? "You" : item.speakerName || activePersona.name;
        return `${who}: ${item.text}`;
      })
      .join("\n");
    try {
      await navigator.clipboard.writeText(formatted);
      setCopiedTranscript(true);
      window.setTimeout(() => setCopiedTranscript(false), 1800);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  };

  const selectedPersona =
    personas.find((p) => p.id === selectedId) || activePersona;

  const callStatusLabel =
    status === "connecting"
      ? "Connecting..."
      : isBotSpeaking
        ? "Speaking..."
        : isBotThinking
          ? "Thinking..."
          : isUserSpeaking
            ? "Listening..."
            : isMicMuted
              ? "Muted"
              : "Listening...";

  const level = status === "ready" ? Math.min(Math.max(audioLevel, 0), 1) : 0;
  const easedLevel = Math.pow(level, 0.7);
  const speakingNow = status === "ready" && (isBotSpeaking || isUserSpeaking);
  const ringScale = speakingNow ? 1 + easedLevel * 0.14 : 1;
  const outerRingScale = speakingNow ? 1 + easedLevel * 0.28 : 1;
  const ambientOpacity =
    status !== "ready" || isMicMuted
      ? isBotSpeaking
        ? 0.28 + easedLevel * 0.36
        : 0.08
      : speakingNow
        ? 0.28 + easedLevel * 0.42
        : 0.14;
  const ringColor =
    status === "ready" && !isMicMuted
      ? activePersona.accent_color
      : undefined;

  const avatarModeClass =
    status === "connecting"
      ? "avatar-ring-wrap avatar-ring-wrap--thinking"
      : status !== "ready" || (isMicMuted && !isBotSpeaking && !isBotThinking)
        ? "avatar-ring-wrap avatar-ring-wrap--muted"
        : isBotSpeaking
          ? "avatar-ring-wrap avatar-ring-wrap--speaking"
          : isBotThinking
            ? "avatar-ring-wrap avatar-ring-wrap--thinking"
            : isUserSpeaking
              ? "avatar-ring-wrap avatar-ring-wrap--user-speaking"
              : "avatar-ring-wrap avatar-ring-wrap--listening";

  if (!inCall) {
    return (
      <main className="picker-screen">
        <header className="picker-topbar">
          <span className="brand-mark">ChorusAI</span>
        </header>

        <section className="picker-center">
          <div className="picker-header">
            <h1>Choose your AI agent</h1>
            <p>Select a persona to begin your conversation</p>
          </div>

          {error && (
            <div className="error-banner" role="alert">
              <span>{error}</span>
              <button
                type="button"
                className="banner-close"
                aria-label="Dismiss error"
                onClick={dismissError}
              >
                ×
              </button>
            </div>
          )}

          <div className="picker-row-wrap">
            <button
              type="button"
              className="carousel-arrow"
              aria-label="Previous agent"
              onClick={() => handleStepPersona(-1)}
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path
                  d="M15 19l-7-7 7-7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            <div className="persona-cards" role="radiogroup" aria-label="AI Personas">
              {personas.map((persona) => {
                const isSelected = persona.id === selectedPersona.id;
                return (
                  <button
                    key={persona.id}
                    type="button"
                    role="radio"
                    aria-checked={isSelected}
                    className={
                      isSelected
                        ? "persona-tile persona-tile--selected"
                        : "persona-tile"
                    }
                    style={
                      isSelected
                        ? { borderColor: persona.accent_color }
                        : undefined
                    }
                    onClick={() => setSelectedId(persona.id)}
                  >
                    <div className="persona-tile-img-wrap">
                      <img
                        src={avatarPath(persona.id)}
                        alt={persona.name}
                        className="persona-tile-img"
                      />
                    </div>
                    <div className="persona-tile-body">
                      <div className="persona-tile-head">
                        <span className="persona-tile-name">{persona.name}</span>
                      </div>
                      <span className="persona-tile-role">{persona.role}</span>
                    </div>
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              className="carousel-arrow"
              aria-label="Next agent"
              onClick={() => handleStepPersona(1)}
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path
                  d="M9 5l7 7-7 7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </div>

          <div className="picker-footer">
            <button
              type="button"
              className="begin-btn"
              onClick={handleBegin}
            >
              {status === "error"
                ? `Try again with ${selectedPersona.name}`
                : `Begin with ${selectedPersona.name}`}
            </button>
            <span className="picker-hint">{selectedPersona.specialty}</span>
          </div>
        </section>

        <div aria-hidden="true" />
      </main>
    );
  }

  return (
    <main
      className={
        drawerOpen ? "call-screen call-screen--drawer-open" : "call-screen"
      }
    >
      <header className="call-topbar">
        <span className="brand-mark">ChorusAI</span>
        <div className="call-meta">
          <span
            className={
              status === "ready"
                ? "call-live-dot call-live-dot--ready"
                : "call-live-dot"
            }
          />
          <span className="call-timer">{formatTimer(elapsedSeconds)}</span>
        </div>
      </header>

      <section className="call-stage" aria-live="polite">
        <div
          className={avatarModeClass}
          style={
            {
              "--ring-accent": activePersona.accent_color,
            } as React.CSSProperties
          }
        >
          <div
            className="avatar-ambient"
            style={{
              opacity: Number(ambientOpacity.toFixed(2)),
              transform: `scale(${(1 + easedLevel * 0.22).toFixed(3)})`,
            }}
            aria-hidden="true"
          />
          <div
            className="avatar-ring avatar-ring--outer"
            style={{
              transform: `scale(${outerRingScale.toFixed(3)})`,
              borderColor: ringColor,
              opacity: speakingNow ? 0.26 + easedLevel * 0.28 : 0.16,
            }}
          />
          {speakingNow && level > 0.08 && (
            <div className="avatar-ripple" aria-hidden="true" />
          )}
          <div
            className="avatar-ring-scale"
            style={{ transform: `scale(${ringScale.toFixed(3)})` }}
          >
            <div className="avatar-halo" aria-hidden="true" />
            <div
              className="avatar-halo-glow"
              style={
                speakingNow
                  ? { opacity: Number((0.28 + easedLevel * 0.45).toFixed(2)) }
                  : undefined
              }
              aria-hidden="true"
            />
          </div>
          <div className="avatar-frame">
            <img
              src={avatarPath(activePersona.id)}
              alt={activePersona.name}
              className="avatar-img"
            />
          </div>
        </div>

        <div className="call-identity">
          <h1>{activePersona.name}</h1>
          <span className="call-status">
            {status === "ready" &&
              (isBotSpeaking || isUserSpeaking || !isMicMuted) &&
              !isBotThinking && (
                <VoiceBars
                  level={level}
                  active={isBotSpeaking || isUserSpeaking}
                  mode={isBotSpeaking ? "speaking" : "listening"}
                  color={isBotSpeaking ? activePersona.accent_color : undefined}
                />
              )}
            {(status === "connecting" || (isBotThinking && !isBotSpeaking)) && (
              <span className="thinking-dots" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
            )}
            <span>{callStatusLabel}</span>
          </span>
        </div>

        <p
          key={liveSubtitle ? `${liveSubtitle.role}:${liveSubtitle.text}` : "empty"}
          className={
            liveSubtitle?.role === "user"
              ? "live-caption live-caption--user"
              : "live-caption"
          }
        >
          {liveSubtitle ? liveSubtitle.text : ""}
        </p>

        {error && (
          <div className="error-banner" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="banner-close"
              aria-label="Dismiss error"
              onClick={dismissError}
            >
              ×
            </button>
          </div>
        )}
      </section>

      <A2UICardList
        cards={uiCards}
        disabled={status !== "ready"}
        onCardAction={sendUiAction}
        onDismissCard={dismissUiCard}
      />

      <footer className="control-bar-wrap" ref={controlBarRef}>
        {handoffNotice && (
          <div className="handoff-toast" role="status">
            {handoffNotice}
          </div>
        )}

        {isMicMuted && !drawerOpen && status === "ready" && (
          <form className="quick-composer" onSubmit={handleSendText}>
            <input
              type="text"
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder={`Message ${activePersona.name}...`}
            />
            <button
              type="submit"
              className="send-btn"
              disabled={!textInput.trim()}
            >
              Send
            </button>
          </form>
        )}

        {switcherOpen && (
          <div className="switch-popover" aria-label="Switch persona">
            {personas.map((persona) => {
              const isActive = persona.id === activePersona.id;
              return (
                <button
                  key={persona.id}
                  type="button"
                  className={
                    isActive
                      ? "switch-chip switch-chip--active"
                      : "switch-chip"
                  }
                  disabled={status !== "ready" || isActive}
                  onClick={() => handleMidCallSwitch(persona.id)}
                >
                  <img
                    src={avatarPath(persona.id)}
                    alt=""
                    className="switch-chip-img"
                  />
                  <span>{persona.name}</span>
                </button>
              );
            })}
          </div>
        )}

        <div className="pill-bar" role="toolbar" aria-label="Call controls">
          <button
            type="button"
            className={isMicMuted ? "pill-btn pill-btn--muted" : "pill-btn"}
            onClick={toggleMic}
            disabled={status !== "ready"}
            aria-label={isMicMuted ? "Unmute microphone" : "Mute microphone"}
          >
            {isMicMuted ? (
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path
                  d="M9 9v3a3 3 0 005.12 2.12M15 9.34V4a3 3 0 00-5.94-.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path
                  d="M17 16.95A7 7 0 015 12v-2m14 0v2a7 7 0 01-.11 1.23M12 19v3M1 1l22 22"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            ) : (
              <VoiceBars
                level={isBotSpeaking ? 0 : level}
                active={status === "ready" && isUserSpeaking}
                mode="listening"
                compact
              />
            )}
            <span className="pill-btn-label">
              {isMicMuted ? "Muted" : "Mute"}
            </span>
          </button>

          <div className="pill-divider" />

          <button
            type="button"
            className={switcherOpen ? "pill-btn pill-btn--active" : "pill-btn"}
            onClick={() => setSwitcherOpen((open) => !open)}
            disabled={status !== "ready"}
            aria-label="Switch persona"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path
                d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM23 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="pill-btn-label">Switch</span>
          </button>

          <div className="pill-divider" />

          <button
            type="button"
            className={drawerOpen ? "pill-btn pill-btn--active" : "pill-btn"}
            onClick={() => setDrawerOpen((open) => !open)}
            aria-label="Toggle transcript"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path
                d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="pill-btn-label">Transcript</span>
          </button>

          <div className="pill-divider" />

          <button
            type="button"
            className="pill-btn pill-btn--end"
            onClick={disconnect}
            aria-label="End call"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path
                d="M6 18L18 6M6 6l12 12"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="pill-btn-label">End</span>
          </button>
        </div>
      </footer>

      {drawerOpen && (
        <div
          className="drawer-backdrop"
          onClick={() => setDrawerOpen(false)}
          role="complementary"
          aria-label="Conversation transcript"
        >
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-head">
              <div className="drawer-title-group">
                <span className="drawer-title">Transcript</span>
                {sentiment && (
                  <span className="drawer-meta" title={sentiment.tone_guidance}>
                    {sentiment.label}
                  </span>
                )}
                {latestLatencyMs !== null && (
                  <span className="drawer-meta drawer-meta--mono">
                    {latestLatencyMs} ms
                  </span>
                )}
              </div>
              <div className="drawer-actions">
                <button
                  type="button"
                  className="drawer-copy-btn"
                  disabled={transcripts.length === 0}
                  onClick={handleCopyTranscript}
                >
                  {copiedTranscript ? "Copied" : "Copy"}
                </button>
                <button
                  type="button"
                  className="icon-close"
                  aria-label="Close transcript"
                  onClick={() => setDrawerOpen(false)}
                >
                  <svg
                    width="16"
                    height="16"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                  >
                    <path
                      d="M6 18L18 6M6 6l12 12"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </button>
              </div>
            </div>

            <div className="drawer-body">
              {transcripts.length === 0 ? (
                <p className="drawer-empty">
                  Messages will appear here as you talk.
                </p>
              ) : (
                transcripts.map((item) =>
                  item.role === "system" ? (
                    <div key={item.id} className="msg-row msg-row--system">
                      {item.text}
                    </div>
                  ) : (
                    <div
                      key={item.id}
                      className={
                        item.role === "user"
                          ? "msg-row msg-row--user"
                          : "msg-row msg-row--assistant"
                      }
                    >
                      <span className="msg-sender">
                        {item.role === "user"
                          ? "You"
                          : item.speakerName || activePersona.name}
                      </span>
                      <div className="msg-bubble">{item.text}</div>
                    </div>
                  )
                )
              )}
              <div ref={transcriptEndRef} />
            </div>

            <form className="drawer-composer" onSubmit={handleSendText}>
              <input
                type="text"
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder={`Message ${activePersona.name}...`}
                disabled={status !== "ready"}
              />
              <button
                type="submit"
                className="send-btn"
                disabled={status !== "ready" || !textInput.trim()}
              >
                Send
              </button>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}
