import { useState } from "react";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { t } from "@/i18n/es-EC";

import {
  useSaveOpenAIKey,
  useTestModel,
  useUpdateModel,
  type ModelUpdate,
  type SettingsPayload,
} from "./queries";

const PROVIDERS = ["ollama", "openai", "fake"] as const;

const PROVIDER_OPTIONS = PROVIDERS.map((value) => ({
  value,
  label: t(`settings.model.providerLabel.${value}`),
}));

/** Status line under the form: never surface raw adapter details for the demo model. */
function statusText(settings: SettingsPayload): string {
  const status = settings.model.status;
  if (!status) return "";
  if (status.provider === "fake") return t("settings.model.demoStatus");
  return status.detail ?? "";
}

/** Model provider, model names, connection test and write-only OpenAI key. */
export function ModelCard({ settings }: { settings: SettingsPayload }) {
  const [form, setForm] = useState<ModelUpdate>(() => modelForm(settings));
  const [apiKey, setApiKey] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const update = useUpdateModel();
  const test = useTestModel();
  const saveKey = useSaveOpenAIKey();

  const patch = (key: keyof ModelUpdate, value: string) => {
    setForm((current) => ({ ...current, [key]: value }));
  };

  const onTest = () => {
    test.mutate(undefined, {
      onSuccess: (result) => {
        setFeedback(
          result.ok
            ? t("settings.model.testOk", { ms: Math.round(result.latency_ms) })
            : t("settings.model.testFail"),
        );
      },
      onError: () => setFeedback(t("settings.model.testFail")),
    });
  };

  const onSave = () => {
    update.mutate(form, {
      onSuccess: () => setFeedback(t("settings.model.saved")),
      onError: () => setFeedback(t("settings.model.saveError")),
    });
  };

  const onSaveKey = () => {
    saveKey.mutate(apiKey, {
      onSuccess: () => {
        setApiKey("");
        setFeedback(t("settings.model.keySaved"));
      },
      onError: () => setFeedback(t("settings.model.saveError")),
    });
  };

  return (
    <Card padding="lg">
      <CardHeader
        title={t("settings.model.title")}
        action={
          <Badge tone={settings.model.openai_key_configured ? "success" : "neutral"}>
            {settings.model.openai_key_configured
              ? t("settings.model.keyConfigured")
              : t("settings.model.keyMissing")}
          </Badge>
        }
      />

      <div className="grid gap-3 md:grid-cols-2">
        <Select
          label={t("settings.model.provider")}
          value={form.provider ?? "ollama"}
          options={PROVIDER_OPTIONS}
          onValueChange={(value) => patch("provider", value)}
        />
        <Input
          label={t("settings.model.chat")}
          value={form.chat_model ?? ""}
          onChange={(event) => patch("chat_model", event.target.value)}
        />
        <Select
          label={t("settings.model.embedProvider")}
          value={form.embed_provider ?? "ollama"}
          options={PROVIDER_OPTIONS}
          onValueChange={(value) => patch("embed_provider", value)}
        />
        <Input
          label={t("settings.model.embed")}
          value={form.embed_model ?? ""}
          onChange={(event) => patch("embed_model", event.target.value)}
        />
        <Input
          label={t("settings.model.ollamaUrl")}
          value={form.ollama_url ?? ""}
          onChange={(event) => patch("ollama_url", event.target.value)}
        />
        <Input
          label={t("settings.model.openai")}
          value={form.openai_model ?? ""}
          onChange={(event) => patch("openai_model", event.target.value)}
        />
      </div>

      <div className="mt-4 border-t border-[var(--border)] pt-4">
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Input
              label={t("settings.model.openaiKey")}
              type="password"
              autoComplete="off"
              placeholder={t("settings.model.openaiKeyPlaceholder")}
              hint={t("settings.model.keyHint")}
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
            />
          </div>
          <Button
            variant="secondary"
            onClick={onSaveKey}
            disabled={apiKey.length < 8}
            loading={saveKey.isPending}
          >
            {t("settings.model.saveKey")}
          </Button>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <p className="type-small text-text-muted" role="status">
          {feedback ?? statusText(settings)}
        </p>
        <div className="flex items-center gap-2">
          <Button variant="secondary" onClick={onTest} loading={test.isPending}>
            {test.isPending ? t("settings.model.testing") : t("settings.model.test")}
          </Button>
          <Button variant="primary" onClick={onSave} loading={update.isPending}>
            {update.isPending ? t("settings.model.saving") : t("settings.model.save")}
          </Button>
        </div>
      </div>
    </Card>
  );
}

function modelForm(settings: SettingsPayload): ModelUpdate {
  const { model } = settings;
  return {
    provider: model.provider,
    chat_model: model.chat_model,
    embed_provider: model.embed_provider,
    embed_model: model.embed_model,
    ollama_url: model.ollama_url,
    openai_model: model.openai_model,
  };
}
