import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { apiFetch } from "@/api/client";
import type { ApprovalPage, ApprovalPayload } from "@/features/approvals/queries";
import type {
  ConversationDetail,
  ConversationPage,
  ConversationSummary,
  MessagePage,
} from "@/features/inbox/queries";
import { t } from "@/i18n/es-EC";
import { asTurnDecision, type TurnDecision } from "@/lib/decisions";

export type SimulatorPersona = {
  id: string;
  name: string;
  phone: string;
  branch: string;
};

export type DemoScenarioMessage = {
  text?: string;
  attachment?: { kind: string; preset_id: string };
  quick_reply?: string;
  delay_ms?: number;
};

export type DemoScenario = {
  id: string;
  title: string;
  description: string;
  persona: string;
  fake_script: string;
  messages: DemoScenarioMessage[];
  min_clock?: string;
};

export type VoicePreset = { id: string; label: string; transcript: string; seconds: number };
export type FilePreset = {
  id: string;
  kind: string;
  label: string;
  mimetype: string;
  size: number;
};
export type LocationPreset = {
  id: string;
  label: string;
  latitude: number;
  longitude: number;
};
export type MediaPresets = {
  voice: VoicePreset[];
  files: FilePreset[];
  location: LocationPreset[];
};

export type SimulatorAttachment = { kind: string; presetId: string };

export type PhoneMessage = {
  id: string;
  sender: "patient" | "agent";
  text: string;
  createdAt: string;
  quickReplies: string[];
  voiceTranscript?: string;
};

export type SimulatorEvent = {
  type: string;
  tool?: string;
  decision?: string;
  rule?: string | null;
  code?: string | null;
  verified?: boolean;
  locked?: boolean;
  args?: Record<string, unknown>;
  duration_ms?: number;
};

type SimulatorReply = {
  id: string;
  text: string;
  quick_replies: string[];
  created_at: string;
};

export type SimulatorResponse = {
  conversation_id: string;
  status: string;
  duplicate: boolean;
  trace_id: string | null;
  decision: TurnDecision | null;
  replies: SimulatorReply[];
  events: SimulatorEvent[];
  approval: ApprovalPayload | null;
  conversation: ConversationSummary | null;
};

export type SendOptions = {
  text?: string;
  attachment?: SimulatorAttachment;
  quickReply?: string;
  scenarioId?: string;
  patientText?: string;
};

const PATIENT_NAME = "Paciente del simulador";

function newClientId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function transcriptFor(
  presets: MediaPresets | undefined,
  options: SendOptions,
): string | undefined {
  if (options.attachment?.kind !== "voice" || !presets) return undefined;
  return presets.voice.find((item) => item.id === options.attachment?.presetId)?.transcript;
}

/** Recover the quick replies stored on an outbound message (reminders, T20). */
function storedQuickReplies(meta: Record<string, unknown> | undefined): string[] {
  const raw = meta?.["quick_replies"];
  return Array.isArray(raw) ? raw.filter((item): item is string => typeof item === "string") : [];
}

function patientLabel(options: SendOptions): string {
  if (options.patientText) return options.patientText;
  if (options.quickReply) return options.quickReply;
  if (options.text) return options.text;
  if (options.attachment?.kind === "voice") return t("simulator.voice");
  if (options.attachment?.kind === "location") return t("simulator.location");
  if (options.attachment?.kind === "image") return t("simulator.image");
  if (options.attachment?.kind === "document") return t("simulator.document");
  if (options.attachment?.kind === "sticker") return t("simulator.sticker");
  return "";
}

/** State and API calls for the WhatsApp simulator phone (S60/T17). */
export function useSimulatorChat(persona: SimulatorPersona, presets?: MediaPresets) {
  const [messages, setMessages] = useState<PhoneMessage[]>([]);
  const [events, setEvents] = useState<SimulatorEvent[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversation, setConversation] = useState<ConversationSummary | null>(null);
  const [decision, setDecision] = useState<TurnDecision | null>(null);
  const [approval, setApproval] = useState<ApprovalPayload | null>(null);
  const [traceId, setTraceId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const phoneRef = useRef(persona.phone);

  useEffect(() => {
    if (phoneRef.current === persona.phone) return;
    phoneRef.current = persona.phone;
    setMessages([]);
    setEvents([]);
    setConversationId(null);
    setConversation(null);
    setDecision(null);
    setApproval(null);
    setTraceId(null);
    setError(null);
  }, [persona.phone]);

  const quickReplies = useMemo(() => {
    for (let index = messages.length - 1; index >= 0; index -= 1) {
      const item = messages[index];
      if (item?.sender === "agent" && item.quickReplies.length > 0) return item.quickReplies;
    }
    return [];
  }, [messages]);

  const send = useCallback(
    async (options: SendOptions): Promise<SimulatorResponse | null> => {
      const label = patientLabel(options);
      const transcript = transcriptFor(presets, options);
      const patientId = `patient-${newClientId()}`;
      setMessages((current) => [
        ...current,
        {
          id: patientId,
          sender: "patient",
          text: label,
          createdAt: new Date().toISOString(),
          quickReplies: [],
          voiceTranscript: transcript,
        },
      ]);
      setSending(true);
      setError(null);
      try {
        const response = await apiFetch<SimulatorResponse>("/channels/simulator/messages", {
          method: "POST",
          body: {
            phone: persona.phone,
            name: persona.name || PATIENT_NAME,
            text: options.text ?? null,
            attachment: options.attachment
              ? { kind: options.attachment.kind, preset_id: options.attachment.presetId }
              : null,
            quick_reply: options.quickReply ?? null,
            scenario_id: options.scenarioId ?? null,
            client_message_id: newClientId(),
          },
        });
        setConversationId(response.conversation_id);
        setConversation(response.conversation);
        setDecision(response.decision);
        setApproval(response.approval);
        setTraceId(response.trace_id);
        setEvents(response.events);
        const replies: PhoneMessage[] = response.replies.map((reply) => ({
          id: reply.id,
          sender: "agent",
          text: reply.text,
          createdAt: reply.created_at,
          quickReplies: reply.quick_replies,
        }));
        setMessages((current) => [...current, ...replies]);
        return response;
      } catch {
        setError("simulator.error");
        return null;
      } finally {
        setSending(false);
      }
    },
    [persona.name, persona.phone, presets],
  );

  const loadHistory = useCallback(async () => {
    if (!persona.phone) return;
    const digits = persona.phone.replace(/\D/g, "");
    try {
      const list = await apiFetch<ConversationPage>("/conversations", {
        query: { limit: 100 },
      });
      const match = list.items.find(
        (item) => item.external_chat_id === `sim:${digits}` && item.status !== "closed",
      );
      if (!match) return;
      const [page, detail, pending] = await Promise.all([
        apiFetch<MessagePage>(`/conversations/${match.id}/messages`, {
          query: { limit: 50 },
        }),
        apiFetch<ConversationDetail>(`/conversations/${match.id}`),
        apiFetch<ApprovalPage>("/approvals", { query: { status: "pending" } }),
      ]);
      setConversationId(match.id);
      setConversation(detail);
      setApproval(pending.items.find((item) => item.conversation_id === match.id) ?? null);
      setMessages(
        page.items.map((message) => ({
          id: message.id,
          sender: message.sender === "patient" ? "patient" : "agent",
          text: message.body,
          createdAt: message.created_at ?? new Date().toISOString(),
          quickReplies: storedQuickReplies(message.meta),
        })),
      );
      const lastDecision = [...page.items]
        .reverse()
        .map((message) => asTurnDecision(message.meta?.["decision"]))
        .find((item): item is TurnDecision => item !== null);
      setDecision(lastDecision ?? null);
      setTraceId(lastDecision?.run_id ?? null);
    } catch {
      // history is best-effort; the simulator still works for new chats
    }
  }, [persona.phone]);

  const playScenario = useCallback(
    async (scenario: DemoScenario) => {
      if (playingId) return;
      setPlayingId(scenario.id);
      try {
        for (const [index, message] of scenario.messages.entries()) {
          await new Promise((resolve) => window.setTimeout(resolve, message.delay_ms ?? 400));
          await send({
            text: message.text,
            attachment: message.attachment
              ? { kind: message.attachment.kind, presetId: message.attachment.preset_id }
              : undefined,
            quickReply: message.quick_reply,
            scenarioId: index === 0 ? scenario.id : undefined,
          });
        }
      } finally {
        setPlayingId(null);
      }
    },
    [playingId, send],
  );

  const reset = useCallback(async () => {
    if (conversationId) {
      try {
        await apiFetch<void>("/channels/simulator/reset", {
          method: "POST",
          body: { phone: persona.phone },
        });
      } catch {
        // the phone is cleared locally even if the server conversation was gone
      }
    }
    setMessages([]);
    setEvents([]);
    setConversationId(null);
    setConversation(null);
    setDecision(null);
    setApproval(null);
    setTraceId(null);
    setError(null);
  }, [conversationId, persona.phone]);

  return {
    messages,
    events,
    conversationId,
    conversation,
    decision,
    approval,
    traceId,
    quickReplies,
    sending,
    playingId,
    error,
    send,
    playScenario,
    reset,
    loadHistory,
  };
}
