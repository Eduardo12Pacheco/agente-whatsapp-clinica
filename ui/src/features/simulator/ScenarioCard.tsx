import { Card, CardHeader } from "@/components/Card";
import { EmptyState } from "@/components/EmptyState";
import { FlaskConical, Play } from "@/components/icons";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

import type { DemoScenario } from "./useSimulatorChat";

/** Click-to-play list of scripted conversations (DESIGN §7). */
export function ScenarioCard({
  scenarios,
  playingId,
  disabled,
  onPlay,
}: {
  scenarios: DemoScenario[];
  playingId: string | null;
  disabled?: boolean;
  onPlay: (scenario: DemoScenario) => void;
}) {
  return (
    <Card className="flex flex-col gap-0">
      <CardHeader title={t("simulator.scenarios")} subtitle={t("simulator.scenariosHint")} />
      {scenarios.length === 0 ? (
        <EmptyState icon={FlaskConical} title={t("simulator.scenariosEmpty")} />
      ) : (
        <ul className="flex flex-col gap-1">
          {scenarios.map((scenario) => {
            const playing = playingId === scenario.id;
            return (
              <li key={scenario.id}>
                <button
                  type="button"
                  onClick={() => onPlay(scenario)}
                  disabled={disabled || (playingId !== null && !playing)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-[var(--radius-input)] px-2 py-2 text-left transition-colors hover:bg-[var(--surface-2)] disabled:cursor-not-allowed disabled:opacity-50",
                    playing && "bg-[var(--accent-soft)]",
                  )}
                >
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span
                      title={scenario.title}
                      className="truncate type-small font-semibold text-text"
                    >
                      {scenario.title}
                    </span>
                    <span
                      title={scenario.description}
                      className="line-clamp-2 type-caption text-text-muted"
                    >
                      {scenario.description}
                    </span>
                    {playing ? (
                      <span className="type-caption text-[var(--accent)]">
                        {t("simulator.playing")}
                      </span>
                    ) : null}
                  </span>
                  <Play
                    className="size-4 shrink-0 text-[var(--accent)]"
                    aria-label={t("simulator.play")}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
