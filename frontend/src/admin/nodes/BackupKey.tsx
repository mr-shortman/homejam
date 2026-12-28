/** The key of all backups. It has to be somewhere else than on the server before the first backup begins. */
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api } from "../../lib/api";
import type { BackupNodes } from "../../lib/types";
import { Button } from "../../ui/Button";
import { CopyField } from "../../ui/CopyField";
import { ConfirmDialog } from "../../ui/Dialog";
import { NODES_KEY } from "./useNodes";

const messages = defineMessages({
  en: {
    title: "Keep the key of the backups",
    warning: "When the server is lost, only this key opens the backups. Put it into your password manager or on paper, not on the server. The backups begin after that.",
    label: "Key of the backups",
    saved: "I have stored it somewhere else",
    show: "Show the key of the backups",
    hide: "Hide the key",
    missingTitle: "The server has lost the key of the backups",
    missing: "Enter the key that you stored. Until then there are no new backups; the old ones are still there.",
    enter: "Use this key",
    lost: "I no longer have it",
    lostTitle: "Make a new key?",
    lostMessage: "Nobody will ever be able to read the backups made so far. Every node then needs an empty folder, and has to be removed here and added again.",
    lostConfirm: "Make a new key",
  },
  de: {
    title: "Bewahre den Schlüssel der Backups auf",
    warning: "Geht der Server verloren, öffnet nur dieser Schlüssel die Backups. Lege ihn in deinen Passwortmanager oder auf Papier, nicht auf den Server. Danach beginnen die Backups.",
    label: "Schlüssel der Backups",
    saved: "Ich habe ihn woanders gespeichert",
    show: "Schlüssel der Backups zeigen",
    hide: "Schlüssel verbergen",
    missingTitle: "Der Server hat den Schlüssel der Backups verloren",
    missing: "Gib den Schlüssel ein, den du gespeichert hast. Bis dahin gibt es keine neuen Backups; die alten sind noch da.",
    enter: "Diesen Schlüssel benutzen",
    lost: "Ich habe ihn nicht mehr",
    lostTitle: "Einen neuen Schlüssel machen?",
    lostMessage: "Die bisherigen Backups kann dann nie wieder jemand lesen. Jede Node braucht einen leeren Ordner und muss hier entfernt und neu hinzugefügt werden.",
    lostConfirm: "Neuen Schlüssel machen",
  },
});

export function BackupKey({ state }: { state: BackupNodes["key"] }) {
  const t = useT(messages);
  const [open, setOpen] = useState(false);
  if (state === "missing") return <MissingKey />;
  if (state === "new" || open) return <ShownKey isNew={state === "new"} onHide={() => setOpen(false)} />;
  return (
    <Button size="sm" className="pointer-coarse:min-h-11" onClick={() => setOpen(true)}>
      <KeyRound size={14} aria-hidden="true" />
      {t("show")}
    </Button>
  );
}

/** Only this part knows the key, so nothing of it is left when it is hidden. */
function ShownKey({ isNew, onHide }: { isNew: boolean; onHide: () => void }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const key = useQuery({
    queryKey: ["nodes", "key"],
    queryFn: () => api.get<{ key: string }>("/api/node-backups/key"),
    gcTime: 0,
  });
  const confirm = useMutation({
    mutationFn: (value: string) => api.post<BackupNodes>("/api/node-backups/key/saved", { key: value }),
    onSuccess: (data) => queryClient.setQueryData(NODES_KEY, data),
  });
  const error = key.error ?? confirm.error;
  return (
    <div className="card space-y-3">
      {isNew && (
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
      {isNew ? (
        <Button
          variant="primary"
          disabled={!key.data || confirm.isPending}
          onClick={() => key.data && confirm.mutate(key.data.key)}
        >
          {t("saved")}
        </Button>
      ) : (
        <Button size="sm" className="pointer-coarse:min-h-11" onClick={onHide}>
          {t("hide")}
        </Button>
      )}
    </div>
  );
}

function MissingKey() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [value, setValue] = useState("");
  const [asking, setAsking] = useState(false);
  const change = useMutation({
    mutationFn: (request: () => Promise<BackupNodes>) => request(),
    onSuccess: (data) => queryClient.setQueryData(NODES_KEY, data),
  });

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    change.mutate(() => api.post<BackupNodes>("/api/node-backups/key/restore", { key: value }));
  }

  return (
    <form className="card space-y-3" onSubmit={handleSubmit}>
      <h3 className="text-sm font-semibold text-danger">{t("missingTitle")}</h3>
      <p className="text-sm text-text-muted">{t("missing")}</p>
      <div>
        <label htmlFor="node-lost-key" className="block text-sm font-medium">
          {t("label")}
        </label>
        <input
          id="node-lost-key"
          className="field mt-1.5"
          value={value}
          autoComplete="off"
          spellCheck={false}
          required
          onChange={(event) => setValue(event.target.value)}
        />
      </div>
      {change.isError && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(change.error, locale)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={change.isPending || !value.trim()}>
          {t("enter")}
        </Button>
        <Button variant="ghost" onClick={() => setAsking(true)}>
          {t("lost")}
        </Button>
      </div>
      <ConfirmDialog
        open={asking}
        title={t("lostTitle")}
        message={t("lostMessage")}
        confirmLabel={t("lostConfirm")}
        danger
        onConfirm={() => change.mutate(() => api.post<BackupNodes>("/api/node-backups/key/forget"))}
        onClose={() => setAsking(false)}
      />
    </form>
  );
}
