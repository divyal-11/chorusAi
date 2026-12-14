import { useCallback, useEffect, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import {
  ProtobufFrameSerializer,
  WebSocketTransport,
} from "@pipecat-ai/websocket-transport";

export type ConnectionStatus = "disconnected" | "connecting" | "ready" | "error";

export interface TranscriptItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  final: boolean;
}

const DEFAULT_WS_URL =
  import.meta.env.VITE_WS_URL || "ws://localhost:7860/ws";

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
  const [error, setError] = useState<string | null>(null);

  const updateStatus = useCallback((next: ConnectionStatus) => {
    statusRef.current = next;
    setStatus(next);
  }, []);

  const upsertTranscript = useCallback(
    (role: "user" | "assistant", text: string, final: boolean) => {
      const cleaned = text.trim();
      if (!cleaned) return;

      setTranscripts((prev) => {
        const last = prev[prev.length - 1];
        if (last && last.role === role && !last.final) {
          const updated = [...prev];
          updated[updated.length - 1] = {
            ...last,
            text: role === "assistant" ? `${last.text} ${cleaned}`.trim() : cleaned,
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
    if (statusRef.current === "connecting" || statusRef.current === "ready") return;
    setError(null);
    updateStatus("connecting");

    try {
      const httpHealthUrl = DEFAULT_WS_URL
        .replace(/^ws:/, "http:")
        .replace(/^wss:/, "https:")
        .replace(/\/ws$/, "/health");
      const healthRes = await fetch(httpHealthUrl);
      if (healthRes.ok) {
        const health = (await healthRes.json()) as {
          status?: string;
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
        "Cannot reach backend at http://localhost:7860. Make sure uvicorn is running."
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
    if (!client || status !== "ready") return;
    const nextEnabled = isMicMuted;
    client.enableMic(nextEnabled);
    setIsMicMuted(!nextEnabled);
  }, [isMicMuted, status]);

  const sendText = useCallback(
    async (text: string) => {
      const client = clientRef.current;
      const trimmed = text.trim();
      if (!client || status !== "ready" || !trimmed) return;
      upsertTranscript("user", trimmed, true);
      await client.sendText(trimmed, { run_immediately: true });
    },
    [status, upsertTranscript]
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
    error,
    connect,
    disconnect,
    toggleMic,
    sendText,
  };
}
