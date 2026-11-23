import { useState } from "react";
import { useLocation, useNavigate } from "react-router";

import logoMark from "@/assets/logo-mark.svg";
import { Button } from "@/components/Button";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";

import { ApiError } from "@/api/client";
import { t } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";

type LocationState = { from?: string };

/** Operator login per DESIGN §5.1. */
export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(username, password);
      const state = location.state as LocationState | null;
      navigate(state?.from ?? "/bandeja", { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError) {
        if (caught.status === 429) setError(t("login.rateLimited"));
        else if (caught.status === 401) setError(t("login.error"));
        else setError(caught.message || t("common.error"));
      } else {
        setError(t("login.networkError"));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 bg-[var(--bg)] p-6">
      <div className="w-[400px] max-w-full rounded-[var(--radius-dialog)] border border-[var(--border)] bg-[var(--surface)] p-6 shadow-[var(--shadow-2)]">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <img src={logoMark} alt={t("app.logoAlt")} className="size-10 text-[var(--accent)]" />
          <p className="type-small text-text-muted">{t("app.name")}</p>
          <h1 className="type-h1 text-text">{t("login.title")}</h1>
        </div>
        {error ? (
          <div className="mb-4">
            <ErrorBanner message={error} />
          </div>
        ) : null}
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <Input
            label={t("login.username")}
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
          />
          <Input
            label={t("login.password")}
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
          <Button type="submit" variant="primary" fullWidth loading={loading}>
            {loading ? t("login.submitting") : t("login.submit")}
          </Button>
        </form>
        <p className="mt-4 text-center type-caption text-text-subtle">{t("login.demoHint")}</p>
      </div>
      <p className="text-center type-caption text-text-subtle">{t("app.footer")}</p>
    </div>
  );
}
