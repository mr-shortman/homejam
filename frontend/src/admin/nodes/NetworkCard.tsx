/** The line of the server: how fast it is, and how much music stays here when nodes have it as well. */
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api } from "../../lib/api";
import type { Network } from "../../lib/types";
import { Button } from "../../ui/Button";

const messages = defineMessages({
  en: {
    title: "Line and space of the server",
    uplink: "Upload of the server (Mbit/s)",
    uplinkHint: "Your router shows it. Then listeners come first: downloads, backups and copies take what is left, and when it gets tight new songs come as AAC instead of lossless. Empty: nothing is held back.",
    now: "Now {count} listen over this line and need {mbit} Mbit/s.",
    nowOne: "Now 1 listens over this line and needs {mbit} Mbit/s.",
    limit: "Music that stays on the server (GB)",
    limitHint: "Songs that nobody has played for the longest time then only lie on nodes: files of users in at least two other places, everything else in one. Empty: everything stays here as well.",
    save: "Save",
  },
  de: {
    title: "Leitung und Platz des Servers",
    uplink: "Upload des Servers (Mbit/s)",
    uplinkHint: "Dein Router zeigt ihn an. Dann haben Hörer Vorrang: Downloads, Backups und Kopien nehmen, was übrig bleibt, und wenn es eng wird, kommen neue Songs als AAC statt verlustfrei. Leer: Nichts wird gebremst.",
    now: "Gerade hören {count} über diese Leitung und brauchen {mbit} Mbit/s.",
    nowOne: "Gerade hört 1 Person über diese Leitung und braucht {mbit} Mbit/s.",
    limit: "Musik, die auf dem Server bleibt (GB)",
    limitHint: "Songs, die am längsten niemand gehört hat, liegen dann nur noch auf Nodes: Dateien der Nutzer an mindestens zwei anderen Orten, alles andere an einem. Leer: Alles bleibt auch hier.",
    save: "Speichern",
  },
});

const URL = "/api/admin/network";
const KEY = ["nodes", "network"];
const REFRESH_MS = 15_000;

const text = (value: number | null | undefined) => value?.toString() ?? "";
const number = (value: string) => (value.trim() === "" ? null : Number(value));

export function NetworkCard({ connected }: { connected: boolean }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const network = useQuery({ queryKey: KEY, queryFn: () => api.get<Network>(URL), refetchInterval: REFRESH_MS });
  // null: as the server has it.
  const [uplink, setUplink] = useState<string | null>(null);
  const [limit, setLimit] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (fields: Partial<Network>) => api.patch<Network>(URL, fields),
    onSuccess: (state) => {
      queryClient.setQueryData(KEY, state);
      setUplink(null);
      setLimit(null);
    },
  });
  const data = network.data;
  if (!data) return null;
  const error = save.error ?? network.error;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    save.mutate({
      ...(uplink !== null && { uplink_mbit: number(uplink) }),
      ...(limit !== null && { music_limit_gb: number(limit) }),
    });
  }

  return (
    <form onSubmit={handleSubmit} className="card space-y-3 text-sm">
      <h3 className="font-medium">{t("title")}</h3>
      <Field id="server-uplink" label={t("uplink")} hint={t("uplinkHint")} min={0.5} value={uplink ?? text(data.uplink_mbit)} onChange={setUplink} />
      {data.listeners > 0 && (
        <p className="tabular-nums">
          {t(data.listeners === 1 ? "nowOne" : "now", { count: data.listeners, mbit: data.reserved_mbit.toLocaleString(locale) })}
        </p>
      )}
      <Field id="server-music-limit" label={t("limit")} hint={t("limitHint")} min={1} value={limit ?? text(data.music_limit_gb)} onChange={setLimit} />
      {error && (
        <p className="text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      <Button type="submit" size="sm" disabled={!connected || save.isPending || (uplink === null && limit === null)}>
        {t("save")}
      </Button>
    </form>
  );
}

interface FieldProps {
  id: string;
  label: string;
  hint: string;
  min: number;
  value: string;
  onChange: (value: string) => void;
}

function Field({ id, label, hint, min, value, onChange }: FieldProps) {
  return (
    <div>
      <label htmlFor={id} className="block font-medium">
        {label}
      </label>
      <input
        id={id}
        type="number"
        min={min}
        step="any"
        className="field mt-1.5 max-w-40"
        value={value}
        aria-describedby={`${id}-hint`}
        onChange={(event) => onChange(event.target.value)}
      />
      <p id={`${id}-hint`} className="mt-1 text-text-muted">
        {hint}
      </p>
    </div>
  );
}
