import type { QueryClient } from "@tanstack/react-query";

/** SSE invalidation map: server event type → query-key prefixes (D29). */
export const SSE_INVALIDATION: Record<string, string[][]> = {
  "conversation.updated": [["conversations"], ["conversation"], ["messages"], ["approvals"]],
  "message.created": [["conversations"], ["conversation"], ["messages"]],
  "approval.created": [["approvals"], ["conversations"]],
  "approval.decided": [["approvals"], ["conversations"]],
  "approval.expired": [["approvals"], ["conversations"]],
  "handoff.created": [["conversations"], ["tickets"]],
  emergency: [["conversations"], ["tickets"]],
  "audit.appended": [["audit"]],
  "trace.created": [["traces"]],
  "channel.status": [["channel-status"]],
  "model.status": [["ready"], ["model-status"]],
  "eval.progress": [["eval"]],
  "reminder.sent": [["reminders"], ["conversations"]],
  "clock.changed": [["clock"], ["ready"]],
};

export type StreamEvent = { type: string; data: unknown; id?: string };

/** Create the authenticated SSE stream and invalidate queries per event. */
export function connectEventStream(
  queryClient: QueryClient,
  options: { onEvent?: (event: StreamEvent) => void; onError?: () => void } = {},
): () => void {
  let source: EventSource | null = null;
  let closed = false;

  const open = () => {
    if (closed) return;
    source = new EventSource("/api/v1/events", { withCredentials: true });
    for (const type of Object.keys(SSE_INVALIDATION)) {
      source.addEventListener(type, (event) => {
        const message = event as MessageEvent<string>;
        let data: unknown = null;
        try {
          data = message.data ? JSON.parse(message.data) : null;
        } catch {
          data = message.data;
        }
        options.onEvent?.({ type, data, id: message.lastEventId });
        for (const prefix of SSE_INVALIDATION[type] ?? []) {
          void queryClient.invalidateQueries({ queryKey: prefix });
        }
      });
    }
    source.onerror = () => {
      options.onError?.();
      source?.close();
      if (!closed) window.setTimeout(open, 2000);
    };
  };

  open();
  return () => {
    closed = true;
    source?.close();
  };
}
