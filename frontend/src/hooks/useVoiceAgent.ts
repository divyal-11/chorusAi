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

const DEFAULT_WS_URL =
  import.meta.env.VITE_WS_URL || "ws://localhost:7860/ws";

const HTTP_BASE_URL = DEFAULT_WS_URL
  .replace(/^ws:/, "http:")
  .replace(/^wss:/, "https:")
  .replace(/\/ws$/, "");

const FALLBACK_PERSONAS: PersonaInfo[] = [
  {
    id: "nova",
    name: "Nova",
    role: "General Coordinator",
    specialty: "Everyday questions and specialist routing",
    accent_color: "#3b82f6",
  },
  {
    id: "atlas",
    name: "Atlas",
    role: "Systems & Code Architect",
    specialty: "Backend, APIs, debugging, and AI architecture",
    accent_color: "#10b981",
  },
  {
    id: "sage",
    name: "Sage",
    role: "Career & Interview Coach",
    specialty: "Mock interviews and resume storytelling",
    accent_color: "#a855f7",
  },
  {
    id: "spark",
    name: "Spark",
    role: "Creative & Study Guide",
    specialty: "Analogies and breaking down tough concepts",
    accent_color: "#f59e0b",
  },
];

export function useVoiceAgent() {
  const clientRef = useRef<PipecatClient | null>(null);
  const statusRef = useRef<ConnectionStatus>("disconnected");
  const botSpeakingRef = useRef(false);

  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [isMicMuted, setIsMicMuted] = useState(false);
  const [isUserSpeaking, setIsUserSpeaking] = useState(false);
  const [isBotSpeaking, setIsBotSpeaking] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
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

  const upsertTranscript = useCallback(
    (role: "user" | "assistant" | "system", text: string, final: boolean) => {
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
          },
        ];
      });
    },
    []
  );

  const connect = useCallback(async () => {
    if (statusRef.current === "connecting" || statusRef.current === "ready") {
      return;
    }
    setError(null);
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
          setIsUserSpeaking(false);
          setIsBotSpeaking(false);
          setAudioLevel(0);
        },
        onUserStartedSpeaking: () => setIsUserSpeaking(true),
        onUserStoppedSpeaking: () => setIsUserSpeaking(false),
        onBotStartedSpeaking: () => {
          botSpeakingRef.current = true;
          setIsBotSpeaking(true);
        },
        onBotStoppedSpeaking: () => {
          botSpeakingRef.current = false;
          setIsBotSpeaking(false);
          setTranscripts((prev) =>
            prev.map((item, idx) =>
              idx === prev.length - 1 && item.role === "assistant"
                ? { ...item, final: true }
                : item
            )
          );
        },
        onUserTranscript: (data) => {
          upsertTranscript("user", data.text, Boolean(data.final));
        },
        onBotOutput: (data) => {
          if (data.text) {
            upsertTranscript(
              "assistant",
              data.text,
              data.spoken_status === "completed"
            );
          }
        },
        onServerMessage: (data) => {
          if (!data || typeof data !== "object") return;
          if (data.type === "persona_switched" && data.persona) {
            const next = data.persona as PersonaInfo;
            setActivePersona(next);
            if (data.previous_persona_id) {
              upsertTranscript(
                "system",
                `Handed off to ${next.name} (${next.role})`,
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
          const detail =
            typeof msg?.data === "object" && msg.data && "error" in msg.data
              ? String((msg.data as { error: unknown }).error)
              : "Connection error";
          setError(detail);
          updateStatus("error");
        },
      },
    });

    clientRef.current = client;

    try {
      await client.connect({ wsUrl: DEFAULT_WS_URL });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to connect to voice server";
      setError(message);
      updateStatus("error");
      clientRef.current = null;
    }
  }, [updateStatus, upsertTranscript]);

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
      setAudioLevel(0);
    }
  }, [updateStatus]);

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

  const sendText = useCallback(
    async (text: string) => {
      const client = clientRef.current;
      const trimmed = text.trim();
      if (!client || statusRef.current !== "ready" || !trimmed) return;
      upsertTranscript("user", trimmed, true);
      await client.sendText(trimmed, { run_immediately: true });
    },
    [upsertTranscript]
  );

  useEffect(() => {
    return () => {
      clientRef.current?.disconnect().catch(() => {});
    };
  }, []);

  return {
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
  };
}
