import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { apiFetch } from "@/api/client";
import { useReady } from "@/api/queries";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { RotateCcw, Smartphone } from "@/components/icons";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { formatDayTime } from "@/lib/format";
import { useClock } from "@/api/queries";

import { OperatorView } from "./OperatorView";
import { PhoneFrame } from "./PhoneFrame";
import { ScenarioCard } from "./ScenarioCard";
import {
  useSimulatorChat,
  type DemoScenario,
  type MediaPresets,
  type SimulatorPersona,
} from "./useSimulatorChat";

type PersonasResponse = { items: SimulatorPersona[] };
type ScenariosResponse = { items: DemoScenario[] };
type PresetsResponse = MediaPresets;

const EMPTY_PERSONA: SimulatorPersona = { id: "", name: "", phone: "", branch: "" };

/** WhatsApp simulator: scenarios, phone frame and the operator mini panel (S60). */
export function SimulatorPage() {
  const ready = useReady();
  const clock = useClock();
  const personas = useQuery({
    queryKey: ["simulator-personas"],
    queryFn: () => apiFetch<PersonasResponse>("/channels/simulator/personas"),
  });
  const scenarios = useQuery({
    queryKey: ["simulator-scenarios"],
    queryFn: () => apiFetch<ScenariosResponse>("/channels/simulator/scenarios"),
  });
  const presets = useQuery({
    queryKey: ["simulator-presets"],
    queryFn: () => apiFetch<PresetsResponse>("/channels/simulator/media-presets"),
  });

  const personaItems = useMemo(() => personas.data?.items ?? [], [personas.data]);
  const [personaId, setPersonaId] = useState<string>("P0002");
  const pendingScenario = useRef<DemoScenario | null>(null);

  const persona =
    personaItems.find((item) => item.id === personaId) ?? personaItems[0] ?? EMPTY_PERSONA;
  const chat = useSimulatorChat(persona, presets.data);
  const scenarioList = scenarios.data?.items ?? [];
  const loadHistory = chat.loadHistory;

  useEffect(() => {
    if (!persona.phone) return;
    void loadHistory();
  }, [loadHistory, persona.phone]);

  useEffect(() => {
    const scenario = pendingScenario.current;
    if (!scenario || !persona.id || persona.id !== scenario.persona) return;
    pendingScenario.current = null;
    void chat.playScenario(scenario);
  }, [chat, persona.id]);

  const playScenario = (scenario: DemoScenario) => {
    if (
      persona.id !== scenario.persona &&
      personaItems.some((item) => item.id === scenario.persona)
    ) {
      pendingScenario.current = scenario;
      setPersonaId(scenario.persona);
      return;
    }
    void chat.playScenario(scenario);
  };

  const provider = ready.data?.model.provider;
  const loading = personas.isLoading || scenarios.isLoading || presets.isLoading;
  const failed = personas.isError || scenarios.isError || presets.isError;
  const personaOptions = personaItems.map((item) => ({
    value: item.id,
    label: `${item.id} · ${item.name}`,
  }));

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("simulator.title")}</h1>
        <Button
          variant="secondary"
          size="sm"
          icon={<RotateCcw className="size-4" aria-hidden="true" />}
          onClick={() => void chat.reset()}
        >
          {t("simulator.reset")}
        </Button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {failed ? (
          <ErrorBanner
            onRetry={() => {
              void personas.refetch();
              void scenarios.refetch();
              void presets.refetch();
            }}
          />
        ) : loading ? (
          <div className="flex flex-col gap-3">
            <Skeleton lines={3} label={t("common.loading")} />
            <Skeleton lines={8} label={t("common.loading")} />
          </div>
        ) : (
          <div className="mx-auto grid max-w-[1220px] grid-cols-1 gap-6 xl:grid-cols-[300px_minmax(390px,1fr)_320px]">
            <div className="flex flex-col gap-3">
              <ScenarioCard
                scenarios={scenarioList}
                playingId={chat.playingId}
                disabled={chat.sending || !persona.id}
                onPlay={playScenario}
              />
              {provider && provider !== "fake" ? (
                <p className="type-caption text-text-muted">{t("simulator.demoNote")}</p>
              ) : null}
            </div>

            <div className="flex min-w-0 flex-col items-center gap-3">
              <div className="flex w-full max-w-[560px] items-end justify-between gap-3">
                <Select
                  label={t("simulator.persona")}
                  value={persona.id || undefined}
                  onValueChange={(value) => {
                    pendingScenario.current = null;
                    setPersonaId(value);
                  }}
                  options={personaOptions}
                  className="w-64"
                />
                <Volatile className="rounded-[var(--radius-pill)] bg-[var(--surface-2)] px-2.5 py-1 type-caption text-text-muted">
                  {clock.data ? formatDayTime(clock.data.now) : t("clock.label")}
                </Volatile>
              </div>
              {persona.id ? (
                <PhoneFrame
                  messages={chat.messages}
                  presets={presets.data}
                  sending={chat.sending}
                  quickReplies={chat.quickReplies}
                  disabled={!persona.id || chat.playingId !== null}
                  onSend={(text) => void chat.send({ text })}
                  onQuickReply={(value) => void chat.send({ quickReply: value })}
                  onAttach={(kind, presetId) => void chat.send({ attachment: { kind, presetId } })}
                />
              ) : (
                <EmptyState icon={Smartphone} title={t("simulator.operator.noConversation")} />
              )}
              {chat.error ? <ErrorBanner message={t("simulator.error")} /> : null}
            </div>

            <OperatorView
              conversation={chat.conversation}
              conversationId={chat.conversationId}
              events={chat.events}
              decision={chat.decision}
              approval={chat.approval}
              onDecided={() => void chat.loadHistory()}
            />
          </div>
        )}
      </div>
    </div>
  );
}
