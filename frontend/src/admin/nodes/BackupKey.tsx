/** The key of all backups. It has to be somewhere else than on the server before the first backup begins. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api } from "../../lib/api";
import type { BackupNodes } from "../../lib/types";
import { Button } from "../../ui/Button";
import { CopyField } from "../../ui/CopyField";
import { NODES_KEY } from "./useNodes";

const messages = defineMessages({
  en: {
    title: "Keep the key of the backups",
    warning: "When the server is lost, only this key opens the backups. Put it into your password manager or on paper, not on the server. The backups begin after that.",
    label: "Key of the backups",
    saved: "I have stored it somewhere else",
    show: "Show the key of the backups",
    hide: "Hide the key",
  },
  de: {
    title: "Bewahre den Schlüssel der Backups auf",
    warning: "Geht der Server verloren, öffnet nur dieser Schlüssel die Backups. Lege ihn in deinen Passwortmanager oder auf Papier, nicht auf den Server. Danach beginnen die Backups.",
    label: "Schlüssel der Backups",
    saved: "Ich habe ihn woanders gespeichert",
    show: "Schlüssel der Backups zeigen",
    hide: "Schlüssel verbergen",
  },
});

export function BackupKey({ saved }: { saved: boolean }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const visible = open || !saved;
  const key = useQuery({
    queryKey: ["nodes", "key"],
    queryFn: () => api.get<{ key: string }>("/api/node-backups/key"),
    enabled: visible,
    // Gone from memory as soon as it is hidden.
    gcTime: 0,
  });
  const confirm = useMutation({
    mutationFn: () => api.post<BackupNodes>("/api/node-backups/key/saved"),
    onSuccess: (data) => queryClient.setQueryData(NODES_KEY, data),
  });
  const error = key.error ?? confirm.error;

  if (!visible) {
    return (
      <Button size="sm" onClick={() => setOpen(true)}>
        <KeyRound size={14} aria-hidden="true" />
        {t("show")}
      </Button>
    );
  }
  return (
    <div className="card space-y-3">
      {!saved && (
        <>
          <h3 className="text-sm font-semibold">{t("title")}</h3>
          <p className="text-sm text-text-muted">{t("warning")}</p>
        </>
      )}
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      {key.data && <CopyField id="node-backup-key" label={t("label")} value={key.data.key} />}
      {saved ? (
        <Button size="sm" onClick={() => setOpen(false)}>
          {t("hide")}
        </Button>
      ) : (
        <Button variant="primary" disabled={!key.data || confirm.isPending} onClick={() => confirm.mutate()}>
          {t("saved")}
        </Button>
      )}
    </div>
  );
}
