import { useCallback, useEffect, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import {
  ProtobufFrameSerializer,
  WebSocketTransport,
} from "@pipecat-ai/websocket-transport";

export type ConnectionStatus = "disconnected" | "connecting" | "ready" | "error";

export interface TranscriptItem {
  id: string;
  role: "user" | "assistant" | "system";
  text: string;
  final: boolean;
  speakerName?: string;
}

function formatConnectionError(err: unknown): string {
  const raw = err instanceof Error ? err.message : String(err || "");
  const name = err instanceof Error ? err.name : "";
  if (
    name === "NotAllowedError" ||
    name === "PermissionDeniedError" ||
    /permission denied|not allowed/i.test(raw)
  ) {
    return "Microphone access was blocked. Allow mic permission in your browser and try again.";
  }
  if (name === "NotFoundError" || /requested device not found|no microphone/i.test(raw)) {
    return "No microphone was found. Connect a microphone and try again.";
  }
  if (/failed to fetch|networkerror|connection refused/i.test(raw)) {
    return "Could not reach the voice server. Make sure the backend is running and try again.";
  }
  return raw || "Could not connect to the voice server. Please try again.";
}

export interface PersonaInfo {
  id: string;
  name: string;
  role: string;
  specialty: string;
  accent_color: string;
}

export interface SentimentInfo {
  label: string;
  confidence: number;
  tone_guidance: string;
  source: string;
}

export interface UiCardAction {
  id: string;
  label: string;
  prompt?: string;
}

export interface UiCardData {
  card_id: string;
  persona_id: string;
  card_type: "info" | "checklist" | "steps";
  title: string;
  subtitle?: string;
  items: string[];
  actions: UiCardAction[];
}

function resolveDefaultWsUrl(): string {
  const configured = import.meta.env.VITE_WS_URL;
  if (configured) return configured;
  if (typeof window !== "undefined" && window.location.port !== "5173") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}/ws`;
  }
  return "ws://localhost:7860/ws";
}

const DEFAULT_WS_URL = resolveDefaultWsUrl();

const HTTP_BASE_URL = DEFAULT_WS_URL
  .replace(/^ws:/, "http:")
  .replace(/^wss:/, "https:")
  .replace(/\/ws$/, "");

const FALLBACK_PERSONAS: PersonaInfo[] = [
  {
    id: "kabir",
    name: "Kabir",
    role: "Laid-Back Hinglish Dost",
    specialty: "Everyday Hinglish chat, banter, and specialist routing",
    accent_color: "#f59e0b",
  },
  {
    id: "aria",
    name: "Aria",
    role: "Devil's Advocate & Debate Partner",
    specialty: "Stress-testing ideas, challenging assumptions, and sharp arguments",
    accent_color: "#f43f5e",
  },
  {
    id: "joe",
    name: "Joe",
    role: "Senior Code & AI Architect",
    specialty: "Backend, APIs, debugging, and AI architecture",
    accent_color: "#10b981",
  },
  {
    id: "sam",
    name: "Sam",
    role: "Fitness, Health & Mindset Coach",
    specialty: "Workout routines, habits, motivation, and mental clarity",
    accent_color: "#3b82f6",
  },
];

export function useVoiceAgent() {
  const clientRef = useRef<PipecatClient | null>(null);
  const statusRef = useRef<ConnectionStatus>("disconnected");
  const botSpeakingRef = useRef(false);
  const sentenceSegmentsRef = useRef<Set<number>>(new Set());
  const activeTurnSegmentsRef = useRef<Map<number, string>>(new Map());
  const activeBotMsgIdRef = useRef<string | null>(null);
  const activePersonaRef = useRef<PersonaInfo>(FALLBACK_PERSONAS[0]);
  const personasRef = useRef<PersonaInfo[]>(FALLBACK_PERSONAS);
  const handoffTimerRef = useRef<number | null>(null);

  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [isMicMuted, setIsMicMuted] = useState(false);
  const [isUserSpeaking, setIsUserSpeaking] = useState(false);
  const [isBotSpeaking, setIsBotSpeaking] = useState(false);
  const [isBotThinking, setIsBotThinking] = useState(false);
  const [handoffNotice, setHandoffNotice] = useState<string | null>(null);
  const [audioLevel, setAudioLevel] = useState(0);
  const [liveSubtitle, setLiveSubtitle] = useState<{
    role: "user" | "assistant";
    text: string;
  } | null>(null);
  const [transcripts, setTranscripts] = useState<TranscriptItem[]>([]);
  const [personas, setPersonas] = useState<PersonaInfo[]>(FALLBACK_PERSONAS);
  const [activePersona, setActivePersona] = useState<PersonaInfo>(
    FALLBACK_PERSONAS[0]
  );
  const [latestLatencyMs, setLatestLatencyMs] = useState<number | null>(null);
  const [sentiment, setSentiment] = useState<SentimentInfo | null>(null);
  const [uiCards, setUiCards] = useState<UiCardData[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${HTTP_BASE_URL}/personas`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: PersonaInfo[] | null) => {
        if (Array.isArray(data) && data.length > 0) {
          personasRef.current = data;
          activePersonaRef.current = data[0];
          setPersonas(data);
          setActivePersona(data[0]);
        }
      })
      .catch(() => {});
  }, []);

  const updateStatus = useCallback((next: ConnectionStatus) => {
    statusRef.current = next;
    setStatus(next);
  }, []);

  const clearHandoffNotice = useCallback(() => {
    if (handoffTimerRef.current !== null) {
      window.clearTimeout(handoffTimerRef.current);
      handoffTimerRef.current = null;
    }
    setHandoffNotice(null);
  }, []);

  const showHandoffNotice = useCallback((text: string) => {
    if (handoffTimerRef.current !== null) {
      window.clearTimeout(handoffTimerRef.current);
    }
    setHandoffNotice(text);
    handoffTimerRef.current = window.setTimeout(() => {
      setHandoffNotice(null);
      handoffTimerRef.current = null;
    }, 3200);
  }, []);

  const upsertTranscript = useCallback(
    (
      role: "user" | "assistant" | "system",
      text: string,
      final: boolean,
      speakerName?: string
    ) => {
      const cleaned = text.trim();
      if (!cleaned) return;

      setTranscripts((prev) => {
        const last = prev[prev.length - 1];
        if (role !== "system" && last && last.role === role && !last.final) {
          const updated = [...prev];
          updated[updated.length - 1] = {
            ...last,
            text:
              role === "assistant"
                ? `${last.text} ${cleaned}`.trim()
                : cleaned,
            final,
            speakerName: last.speakerName || speakerName,
          };
          return updated;
        }
        return [
          ...prev,
          {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            role,
            text: cleaned,
            final,
            speakerName:
              role === "assistant"
                ? speakerName || activePersonaRef.current.name
                : undefined,
          },
        ];
      });
    },
    []
  );

  const connect = useCallback(async (initialPersonaId?: string) => {
    if (statusRef.current === "connecting" || statusRef.current === "ready") {
      return;
    }
    if (initialPersonaId) {
      const match = personasRef.current.find((p) => p.id === initialPersonaId);
      if (match) {
        activePersonaRef.current = match;
        setActivePersona(match);
      }
    }
    setError(null);
    setTranscripts([]);
    setUiCards([]);
    setSentiment(null);
    setLatestLatencyMs(null);
    setIsBotThinking(false);
    setLiveSubtitle(null);
    clearHandoffNotice();
    sentenceSegmentsRef.current.clear();
    activeTurnSegmentsRef.current.clear();
    activeBotMsgIdRef.current = null;
    updateStatus("connecting");

    try {
      const healthRes = await fetch(`${HTTP_BASE_URL}/health`);
      if (healthRes.ok) {
        const health = (await healthRes.json()) as {
          missing_keys?: string[];
        };
        if (health.missing_keys && health.missing_keys.length > 0) {
          setError(
            `Add your API keys in backend/.env first: ${health.missing_keys.join(", ")}`
          );
          updateStatus("error");
          return;
        }
      }
    } catch {
      setError(
        `Cannot reach backend at ${HTTP_BASE_URL}. Make sure uvicorn is running.`
      );
      updateStatus("error");
      return;
    }

    const client = new PipecatClient({
      transport: new WebSocketTransport({
        serializer: new ProtobufFrameSerializer(),
        recorderSampleRate: 16000,
        playerSampleRate: 16000,
      }),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onBotReady: () => {
          updateStatus("ready");
          setIsMicMuted(false);
        },
        onDisconnected: () => {
          updateStatus("disconnected");
          botSpeakingRef.current = false;
          activeTurnSegmentsRef.current.clear();
          activeBotMsgIdRef.current = null;
          clearHandoffNotice();
          setIsUserSpeaking(false);
          setIsBotSpeaking(false);
          setIsBotThinking(false);
          setLiveSubtitle(null);
          setAudioLevel(0);
        },
        onUserStartedSpeaking: () => {
          setIsUserSpeaking(true);
          setIsBotThinking(false);
          const interruptedId = activeBotMsgIdRef.current;
          if (interruptedId) {
            activeTurnSegmentsRef.current.clear();
            activeBotMsgIdRef.current = null;
            setTranscripts((prev) =>
              prev.map((item) =>
                item.id === interruptedId ? { ...item, final: true } : item
              )
            );
          }
        },
        onUserStoppedSpeaking: () => setIsUserSpeaking(false),
        onBotLlmStarted: () => {
          if (!botSpeakingRef.current) {
            setIsBotThinking(true);
          }
        },
        onBotStartedSpeaking: () => {
          botSpeakingRef.current = true;
          setIsBotThinking(false);
          setIsBotSpeaking(true);
        },
        onBotStoppedSpeaking: () => {
          botSpeakingRef.current = false;
          setIsBotThinking(false);
          setIsBotSpeaking(false);
          const finishedId = activeBotMsgIdRef.current;
          activeTurnSegmentsRef.current.clear();
          activeBotMsgIdRef.current = null;
          setTranscripts((prev) =>
            prev.map((item, idx) =>
              (finishedId && item.id === finishedId) ||
              (idx === prev.length - 1 && item.role === "assistant")
                ? { ...item, final: true }
                : item
            )
          );
        },
        onUserTranscript: (data) => {
          const cleaned = data.text?.trim();
          if (cleaned) {
            setLiveSubtitle({ role: "user", text: cleaned });
          }
          upsertTranscript("user", data.text, Boolean(data.final));
        },
        onBotOutput: (data) => {
          const cleaned = data.text?.trim();
          if (!cleaned) return;
          const outputType =
            data.output_type || data.aggregated_by || data.text_type;
          const segId =
            typeof data.segment_id === "number" ? data.segment_id : null;

          if (data.will_be_spoken || outputType === "sentence") {
            const isSpeakingNow =
              data.spoken_status === "in-progress" ||
              data.spoken_status === "completed";
            if (isSpeakingNow || activeTurnSegmentsRef.current.size === 0) {
              setLiveSubtitle((prev) =>
                prev && prev.role === "assistant" && prev.text === cleaned
                  ? prev
                  : { role: "assistant", text: cleaned }
              );
            }

            if (segId !== null) {
              sentenceSegmentsRef.current.add(segId);
              activeTurnSegmentsRef.current.set(segId, cleaned);
              const combined = Array.from(
                activeTurnSegmentsRef.current.values()
              ).join(" ");
              const targetId =
                activeBotMsgIdRef.current ||
                `bot-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
              activeBotMsgIdRef.current = targetId;

              setTranscripts((prev) => {
                const idx = prev.findIndex((item) => item.id === targetId);
                if (idx !== -1) {
                  if (prev[idx].text === combined) return prev;
                  const updated = [...prev];
                  updated[idx] = {
                    ...updated[idx],
                    text: combined,
                    final: false,
                  };
                  return updated;
                }
                return [
                  ...prev,
                  {
                    id: targetId,
                    role: "assistant",
                    text: combined,
                    final: false,
                    speakerName: activePersonaRef.current.name,
                  },
                ];
              });
              return;
            }

            setTranscripts((prev) => {
              const last = prev[prev.length - 1];
              if (last && last.role === "assistant" && !last.final) {
                if (last.text === cleaned || last.text.includes(cleaned)) {
                  return prev;
                }
                const updated = [...prev];
                updated[updated.length - 1] = {
                  ...last,
                  text: `${last.text} ${cleaned}`.trim(),
                  final: data.spoken_status === "completed",
                };
                return updated;
              }
              return [
                ...prev,
                {
                  id: `bot-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
                  role: "assistant",
                  text: cleaned,
                  final: data.spoken_status === "completed",
                  speakerName: activePersonaRef.current.name,
                },
              ];
            });
            return;
          }

          if (segId !== null && sentenceSegmentsRef.current.has(segId)) {
            return;
          }
          if (outputType === "word" && activeBotMsgIdRef.current) {
            return;
          }
          upsertTranscript(
            "assistant",
            cleaned,
            data.spoken_status === "completed"
          );
        },
        onServerMessage: (data) => {
          if (!data || typeof data !== "object") return;
          if (data.type === "persona_switched" && data.persona) {
            const next = data.persona as PersonaInfo;
            const prevName = activePersonaRef.current.name;
            activePersonaRef.current = next;
            setActivePersona(next);
            if (data.previous_persona_id) {
              activeTurnSegmentsRef.current.clear();
              activeBotMsgIdRef.current = null;
              showHandoffNotice(`${prevName} → ${next.name}`);
              upsertTranscript(
                "system",
                `Switched from ${prevName} to ${next.name}`,
                true
              );
            }
          } else if (
            data.type === "latency_metric" &&
            typeof data.response_ms === "number"
          ) {
            setLatestLatencyMs(Math.round(data.response_ms));
          } else if (data.type === "sentiment_updated" && data.sentiment) {
            setSentiment(data.sentiment as SentimentInfo);
          } else if (data.type === "ui_card" && data.card) {
            const card = data.card as UiCardData;
            setUiCards((prev) => [card, ...prev].slice(0, 6));
          }
        },
        onClientUserAudioLevel: (level) => {
          if (!botSpeakingRef.current) {
            setAudioLevel(level);
          }
        },
        onClientBotAudioLevel: (level) => {
          setAudioLevel(level);
        },
        onError: (msg) => {
          const payload =
            typeof msg?.data === "object" && msg.data
              ? (msg.data as { error?: unknown; fatal?: unknown })
              : null;
          const detail = payload?.error
            ? formatConnectionError(new Error(String(payload.error)))
            : "Something went wrong during the voice session.";
          const isFatal =
            payload?.fatal === true || statusRef.current === "connecting";
          setError(detail);
          setIsBotThinking(false);
          if (isFatal) {
            updateStatus("error");
          }
        },
      },
    });

    clientRef.current = client;

    try {
      const wsUrl = initialPersonaId
        ? `${DEFAULT_WS_URL}?persona=${encodeURIComponent(initialPersonaId)}`
        : DEFAULT_WS_URL;
      await client.connect({ wsUrl });
    } catch (err) {
      setError(formatConnectionError(err));
      updateStatus("error");
      clientRef.current = null;
    }
  }, [clearHandoffNotice, showHandoffNotice, updateStatus, upsertTranscript]);

  const disconnect = useCallback(async () => {
    const client = clientRef.current;
    if (!client) return;
    try {
      await client.disconnect();
    } finally {
      clientRef.current = null;
      botSpeakingRef.current = false;
      updateStatus("disconnected");
      setIsUserSpeaking(false);
      setIsBotSpeaking(false);
      setIsBotThinking(false);
      setLiveSubtitle(null);
      clearHandoffNotice();
      setAudioLevel(0);
      sentenceSegmentsRef.current.clear();
      activeTurnSegmentsRef.current.clear();
      activeBotMsgIdRef.current = null;
    }
  }, [clearHandoffNotice, updateStatus]);

  const toggleMic = useCallback(() => {
    const client = clientRef.current;
    if (!client || statusRef.current !== "ready") return;
    const nextEnabled = isMicMuted;
    client.enableMic(nextEnabled);
    setIsMicMuted(!nextEnabled);
  }, [isMicMuted]);

  const switchPersona = useCallback((personaId: string) => {
    const client = clientRef.current;
    if (!client || statusRef.current !== "ready") return;
    client.sendClientMessage("switch_persona", { persona_id: personaId });
  }, []);

  const sendUiAction = useCallback(
    (payload: {
      card_id: string;
      card_title: string;
      action_label: string;
      item_text?: string;
      checked?: boolean;
    }) => {
      const client = clientRef.current;
      if (!client || statusRef.current !== "ready") return;
      client.sendClientMessage("ui_action", payload);
    },
    []
  );

  const dismissUiCard = useCallback((cardId: string) => {
    setUiCards((prev) => prev.filter((card) => card.card_id !== cardId));
  }, []);

  const dismissError = useCallback(() => {
    setError(null);
  }, []);

  const sendText = useCallback(
    async (text: string) => {
      const client = clientRef.current;
      const trimmed = text.trim();
      if (!client || statusRef.current !== "ready" || !trimmed) return;
      upsertTranscript("user", trimmed, true);
      setLiveSubtitle({ role: "user", text: trimmed });
      setIsBotThinking(true);
      await client.sendText(trimmed, { run_immediately: true });
    },
    [upsertTranscript]
  );

  useEffect(() => {
    return () => {
      if (handoffTimerRef.current !== null) {
        window.clearTimeout(handoffTimerRef.current);
      }
      clientRef.current?.disconnect().catch(() => {});
    };
  }, []);

  return {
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
  };
}
