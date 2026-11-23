import { useState } from "react";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { Dialog } from "@/components/Dialog";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/Table";
import { t, ROLES } from "@/i18n/es-EC";

import { useCreateUser, useUsers, type User } from "./queries";

const ROLES_LIST: User["role"][] = ["recepcion", "clinician", "admin"];

/** Local accounts table and the create-user dialog (admin only, DESIGN §5.7). */
export function UsersCard() {
  const users = useUsers();
  const create = useCreateUser();
  const [open, setOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [role, setRole] = useState<User["role"]>("recepcion");
  const [password, setPassword] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const submit = () => {
    create.mutate(
      { username, role, password },
      {
        onSuccess: () => {
          setOpen(false);
          setUsername("");
          setPassword("");
          setFeedback(t("settings.users.created"));
        },
        onError: () => setFeedback(t("settings.users.error")),
      },
    );
  };

  return (
    <Card padding="lg">
      <CardHeader
        title={t("settings.users.title")}
        action={
          <Button variant="primary" onClick={() => setOpen(true)}>
            {t("settings.users.new")}
          </Button>
        }
      />
      {users.isError ? (
        <ErrorBanner onRetry={() => void users.refetch()} />
      ) : users.isLoading || !users.data ? (
        <Skeleton lines={4} label={t("settings.loading")} />
      ) : users.data.items.length === 0 ? (
        <p className="type-small text-text-muted">{t("settings.users.empty")}</p>
      ) : (
        <Table aria-label={t("settings.users.title")}>
          <THead>
            <TR>
              <TH>{t("settings.users.col.user")}</TH>
              <TH>{t("settings.users.col.role")}</TH>
              <TH>{t("settings.users.col.status")}</TH>
            </TR>
          </THead>
          <TBody>
            {users.data.items.map((user) => (
              <TR key={user.id}>
                <TD className="type-mono">{user.username}</TD>
                <TD>{t(ROLES[user.role])}</TD>
                <TD>
                  <Badge tone={user.disabled ? "neutral" : "success"}>
                    {user.disabled
                      ? t("settings.users.status.disabled")
                      : t("settings.users.status.active")}
                  </Badge>
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      )}
      <p className="mt-2 type-small text-text-muted" role="status">
        {feedback ?? ""}
      </p>

      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t("settings.users.newTitle")}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="primary"
              onClick={submit}
              loading={create.isPending}
              disabled={username.length < 3 || password.length < 8}
            >
              {create.isPending ? t("settings.users.creating") : t("settings.users.create")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <Input
            label={t("settings.users.username")}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <Select
            label={t("settings.users.role")}
            value={role}
            options={ROLES_LIST.map((value) => ({ value, label: t(ROLES[value]) }))}
            onValueChange={(value) => setRole(value as User["role"])}
          />
          <Input
            label={t("settings.users.password")}
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
      </Dialog>
    </Card>
  );
}
