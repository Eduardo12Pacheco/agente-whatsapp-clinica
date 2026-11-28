import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { useEffect, useLayoutEffect, useRef } from "react";
import { Link, useNavigate } from "react-router";

import { Badge, StatusBadge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { ChatBubble } from "@/components/ChatBubble";
import { Composer } from "@/components/Composer";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { IconButton } from "@/components/IconButton";
import { Ellipsis, Info, Settings, ShieldCheck } from "@/components/icons";
import { Pane } from "@/components/Pane";
import { Skeleton } from "@/components/Skeleton";
import { SystemEventLine } from "@/components/SystemEventLine";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatTime } from "@/lib/format";

import {
  markConversationRead,
  useAgentContext,
  useCloseConversation,
  useMessages,
  useReturnToAgent,
  useSendOperatorMessage,
  useTakeover,
  type ConversationDetail,
  type MessagePayload,
} from "./queries";

type Props = {
  conversation: ConversationDetail;
  role: string;
  currentUserId: string | null;
  className?: string;
  onOpenContext?: () => void;
  onBack?: () => void;
};

function verificationBadge(conversation: ConversationDetail) {
  const status = conversation.verification.status;
  if (status === "verified" && conversation.patient) {
    return (
      <Badge tone="success">
        {t("inbox.verification.verified", { id: conversation.patient.id })}
      </Badge>
    );
  }
  if (status === "locked") {
    return <Badge tone="danger">{t("inbox.verification.locked")}</Badge>;
  }
  return <Badge tone="neutral">{t("inbox.verification.anonymous")}</Badge>;
}

function messageBubble(message: MessagePayload) {
  if (message.direction === "in") {
    const transcript = message.meta["transcript"];
    return (
      <ChatBubble
        key={message.id}
        variant="patient"
        voice={message.kind === "voice"}
        time={message.created_at ? formatTime(message.created_at) : undefined}
      >
        {message.kind === "voice" && typeof transcript === "string"
          ? t("simulator.voiceTranscript", { text: transcript })
          : message.body}
      </ChatBubble>
    );
  }
  return (
    <ChatBubble
      key={message.id}
      variant={message.sender === "operator" ? "operator" : "agent"}
      author={message.sender === "operator" ? t("chat.operator") : undefined}
      time={message.created_at ? formatTime(message.created_at) : undefined}
    >
      {message.body}
    </ChatBubble>
  );
}

/** Conversation pane: messages, tool-call events, takeover/return and composer. */
export function ConversationPane({
  conversation,
  currentUserId,
  className,
  onOpenContext,
  onBack,
}: Props) {
  const navigate = useNavigate();
  const messages = useMessages(conversation.id);
  const agent = useAgentContext(conversation.id);
  const takeover = useTakeover();
  const returnToAgent = useReturnToAgent();
  const close = useCloseConversation();
  const send = useSendOperatorMessage(conversation.id);
  const topRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const scrollState = useRef<{ conversationId: string | null; count: number }>({
    conversationId: null,
    count: 0,
  });

  const pages = messages.data?.pages ?? [];
  const ordered = [...pages].reverse().flatMap((page) => page.items);
  const canReply = conversation.status === "human" && conversation.owner_user_id === currentUserId;
  const name = conversation.patient?.full_name ?? conversation.display_name ?? t("inbox.unknown");

  useEffect(() => {
    void markConversationRead(conversation.id);
  }, [conversation.id]);

  useLayoutEffect(() => {
    const container = scrollRef.current;
    if (!container) return;
    const previous = scrollState.current;
    const firstLoad = previous.conversationId !== conversation.id;
    const initialMessages = previous.count === 0 && ordered.length > 0;
    const nearBottom =
      container.scrollHeight - container.scrollTop - container.clientHeight < 80;
    if (firstLoad || initialMessages || (ordered.length > previous.count && nearBottom)) {
      container.scrollTop = container.scrollHeight;
    }
    scrollState.current = { conversationId: conversation.id, count: ordered.length };
  }, [conversation.id, ordered.length]);

  useEffect(() => {
    const container = topRef.current?.parentElement;
    if (!container) return undefined;
    const onScroll = () => {
      if (container.scrollTop < 80 && messages.hasNextPage && !messages.isFetchingNextPage) {
        void messages.fetchNextPage();
      }
    };
    container.addEventListener("scroll", onScroll);
    return () => container.removeEventListener("scroll", onScroll);
  }, [messages]);

  const copyId = () => {
    void navigator.clipboard?.writeText(conversation.id);
  };

  return (
    <Pane
      aria-label={t("inbox.title")}
      contentRef={scrollRef}
      contentTestId="conversation-scroll"
      className={cn("min-w-0 flex-1", className)}
      title={
        <div className="flex min-w-0 flex-col">
          <span title={name} className="truncate type-h3 text-text">
            {name}
          </span>
          <Volatile
            title={conversation.id}
            className="truncate font-mono type-caption text-text-subtle"
          >
            {conversation.id}
          </Volatile>
        </div>
      }
      footer={
        canReply ? (
          <Composer
            placeholder={t("inbox.composerPlaceholderOwner")}
            onSend={(text) => send.mutate(text)}
            disabled={send.isPending}
          />
        ) : (
          <div className="flex items-center gap-2 border-t border-[var(--border)] p-3 type-small text-text-muted">
            <ShieldCheck className="size-4" aria-hidden="true" />
            {t("inbox.agentAttending")}
          </div>
        )
      }
      actions={
        <div className="flex items-center gap-2">
          {onBack ? (
            <Button variant="ghost" size="sm" className="lg:hidden" onClick={onBack}>
              {t("common.back")}
            </Button>
          ) : null}
          {onOpenContext ? (
            <IconButton
              label={t("inbox.context.open")}
              className="xl:hidden"
              onClick={onOpenContext}
            >
              <Info className="size-4" aria-hidden="true" />
            </IconButton>
          ) : null}
          <div className="hidden items-center gap-1.5 md:flex">
            {verificationBadge(conversation)}
            <StatusBadge status={conversation.status} />
          </div>
          {canReply ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => returnToAgent.mutate(conversation.id)}
              loading={returnToAgent.isPending}
            >
              {t("inbox.action.return")}
            </Button>
          ) : (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => takeover.mutate(conversation.id)}
              loading={takeover.isPending}
            >
              {t("inbox.action.takeover")}
            </Button>
          )}
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <IconButton label={t("inbox.action.more")}>
                <Ellipsis className="size-4" aria-hidden="true" />
              </IconButton>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content
                align="end"
                sideOffset={4}
                className="z-50 min-w-48 rounded-[var(--radius-input)] border border-[var(--border)] bg-[var(--surface)] p-1 shadow-[var(--shadow-2)]"
              >
                <DropdownMenu.Item
                  onSelect={() => navigate(`/pacientes/${conversation.patient_id ?? ""}`)}
                  disabled={!conversation.patient_id}
                  className="flex h-8 cursor-pointer items-center rounded px-2 type-small text-text outline-none data-[highlighted]:bg-[var(--surface-2)] data-[disabled]:opacity-50"
                >
                  {t("inbox.action.viewPatient")}
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={copyId}
                  className="flex h-8 cursor-pointer items-center rounded px-2 type-small text-text outline-none data-[highlighted]:bg-[var(--surface-2)]"
                >
                  {t("inbox.action.copyId")}
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={() => close.mutate(conversation.id)}
                  className="flex h-8 cursor-pointer items-center rounded px-2 type-small text-[var(--danger)] outline-none data-[highlighted]:bg-[var(--danger-soft)]"
                >
                  {t("inbox.action.close")}
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </div>
      }
    >
      <div className="flex min-h-full flex-col gap-3 p-4">
        {conversation.status === "pending_approval" ? (
          <div className="flex items-center justify-between gap-3 rounded-[var(--radius-card)] bg-[var(--warning-soft)] px-3 py-2 type-small text-[var(--warning-fg)]">
            <span>{t("inbox.pendingApproval")}</span>
            <Link to="/aprobaciones" className="shrink-0 underline">
              {t("inbox.pendingApprovalLink")}
            </Link>
          </div>
        ) : null}
        {conversation.status !== "human" ? (
          <div className="flex items-center gap-2 rounded-[var(--radius-card)] bg-[var(--info-soft)] px-3 py-2 type-small text-[var(--info-fg)]">
            <Info className="size-4 shrink-0" aria-hidden="true" />
            {t("inbox.agentAttending")}
          </div>
        ) : null}

        <div ref={topRef} />
        {messages.hasNextPage ? (
          <div className="flex justify-center">
            <Button
              variant="ghost"
              size="sm"
              loading={messages.isFetchingNextPage}
              onClick={() => void messages.fetchNextPage()}
            >
              {t("inbox.loadOlder")}
            </Button>
          </div>
        ) : null}

        {messages.isLoading ? (
          <div className="flex flex-col gap-3" aria-label={t("inbox.messagesLoading")}>
            <Skeleton lines={2} label={t("inbox.messagesLoading")} />
            <Skeleton lines={3} label={t("inbox.messagesLoading")} />
          </div>
        ) : messages.isError ? (
          <ErrorBanner message={t("inbox.errorMessages")} onRetry={() => void messages.refetch()} />
        ) : ordered.length === 0 ? (
          <EmptyState icon={Settings} title={t("inbox.noMessages")} />
        ) : (
          <div className="flex flex-col gap-3">
            {ordered.map((message) => messageBubble(message))}
          </div>
        )}

        {agent.data?.tool_calls.length ? (
          <div className="flex flex-col gap-1">
            {agent.data.tool_calls.map((call, index) => (
              <SystemEventLine
                key={`${call.tool}-${index}`}
                icon={<Settings className="size-3" aria-hidden="true" />}
                label={t("inbox.event.tool", {
                  tool: call.tool,
                  decision:
                    call.decision === "allow"
                      ? t("inbox.event.allow")
                      : call.decision === "approval"
                        ? t("inbox.event.approval")
                        : t("inbox.event.deny"),
                })}
                details={
                  <div className="flex flex-col gap-1">
                    {call.rule ? (
                      <p className="type-caption text-text-muted">
                        {t("inbox.event.rule", { rule: call.rule })}
                      </p>
                    ) : null}
                    {call.code ? (
                      <p className="type-caption text-text-muted">
                        {t("inbox.event.code", { code: call.code })}
                      </p>
                    ) : null}
                    <p className="type-caption text-text-subtle">
                      {t("inbox.event.duration", { ms: Math.round(call.duration_ms) })}
                    </p>
                    <p className="type-caption text-text-subtle">{t("inbox.event.args")}</p>
                    <pre className="overflow-x-auto rounded bg-[var(--surface-2)] p-2 font-mono type-caption text-text">
                      {JSON.stringify(call.args, null, 2)}
                    </pre>
                  </div>
                }
              />
            ))}
          </div>
        ) : null}
      </div>
    </Pane>
  );
}
