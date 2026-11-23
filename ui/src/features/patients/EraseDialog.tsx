import { useState } from "react";

import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { Input } from "@/components/Input";
import { t } from "@/i18n/es-EC";

import { useErasePatient } from "./queries";

/** LOPDP erasure dialog: the operator must type the patient id (DESIGN §5.5). */
export function EraseDialog({
  patientId,
  open,
  onOpenChange,
  onErased,
}: {
  patientId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onErased?: () => void;
}) {
  const [confirmId, setConfirmId] = useState("");
  const erase = useErasePatient(patientId);
  const mismatch = confirmId.length > 0 && confirmId !== patientId;

  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        if (!value) {
          setConfirmId("");
          erase.reset();
        }
        onOpenChange(value);
      }}
      title={t("patients.eraseTitle")}
      description={t("patients.eraseBody")}
      footer={
        <>
          <Button
            variant="secondary"
            disabled={erase.isPending}
            onClick={() => onOpenChange(false)}
          >
            {t("common.cancel")}
          </Button>
          <Button
            variant="danger"
            disabled={confirmId !== patientId || erase.isPending}
            loading={erase.isPending}
            onClick={() =>
              erase.mutate(undefined, {
                onSuccess: () => {
                  setConfirmId("");
                  onErased?.();
                },
              })
            }
          >
            {t("patients.eraseConfirm")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <Input
          label={t("patients.eraseIdLabel")}
          value={confirmId}
          autoComplete="off"
          onChange={(event) => setConfirmId(event.target.value)}
          error={mismatch ? t("patients.eraseMismatch") : undefined}
          hint={patientId}
        />
        {erase.isError ? (
          <p className="type-caption text-[var(--danger)]">{t("common.error")}</p>
        ) : null}
      </div>
    </Dialog>
  );
}
