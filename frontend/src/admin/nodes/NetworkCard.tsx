/** The line of the server: how fast it is, and how much music stays here when nodes have it as well. */
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api } from "../../lib/api";
import type { Network } from "../../lib/types";
import { Button } from "../../ui/Button";
import { GroupHead, SwitchRow } from "../../ui/Setting";

const messages = defineMessages({
  en: {
    title: "Line and space of the server",
    uplink: "Upload of the server (Mbit/s)",
    uplinkHint: "Your router shows it. Then listeners come first: downloads, backups and copies take what is left, and when it gets tight new songs come as AAC instead of lossless. Empty: nothing is held back.",
    now: "Now {count} listen over this line and need {mbit} Mbit/s.",
    nowOne: "Now 1 listens over this line and needs {mbit} Mbit/s.",
    offload: "Move rarely played songs to nodes",
    offloadHint: "Songs that nobody has played for the longest time then only lie on nodes. Playing one brings it back.",
    offloadMore: "What stays on the server",
    offloadDetails: "Files of users are only deleted here when they are in at least two other places, everything else when it is in one. Nodes only have an AAC copy of MP3 files and the like, so of those that users have added the original stays here. Music folders always stay as they are.",
    limit: "Music that stays on the server (GB)",
    save: "Save",
  },
  de: {
    title: "Leitung und Platz des Servers",
    uplink: "Upload des Servers (Mbit/s)",
    uplinkHint: "Dein Router zeigt ihn an. Dann haben Hörer Vorrang: Downloads, Backups und Kopien nehmen, was übrig bleibt, und wenn es eng wird, kommen neue Songs als AAC statt verlustfrei. Leer: Nichts wird gebremst.",
    now: "Gerade hören {count} über diese Leitung und brauchen {mbit} Mbit/s.",
    nowOne: "Gerade hört 1 Person über diese Leitung und braucht {mbit} Mbit/s.",
    offload: "Selten gehörte Songs auf Nodes auslagern",
    offloadHint: "Songs, die am längsten niemand gehört hat, liegen dann nur noch auf Nodes. Beim Abspielen kommen sie zurück.",
    offloadMore: "Was auf dem Server bleibt",
    offloadDetails: "Dateien der Nutzer werden hier erst gelöscht, wenn sie an mindestens zwei anderen Orten sind, alles andere, wenn es an einem ist. Von MP3-Dateien und Ähnlichem haben die Nodes nur eine AAC-Kopie, darum bleibt bei Dateien der Nutzer das Original hier. Musikordner bleiben immer unverändert.",
    limit: "Musik, die auf dem Server bleibt (GB)",
    save: "Speichern",
  },
});

const URL = "/api/admin/network";
const KEY = ["nodes", "network"];
const REFRESH_MS = 15_000;
/** What the field begins with when the songs may move. */
const FIRST_LIMIT_GB = 50;

const text = (value: number | null | undefined) => value?.toString() ?? "";
const number = (value: string) => (value.trim() === "" ? null : Number(value));

export function NetworkCard({ connected }: { connected: boolean }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const network = useQuery({ queryKey: KEY, queryFn: () => api.get<Network>(URL), refetchInterval: REFRESH_MS });
  // null: as the server has it.
  const [uplink, setUplink] = useState<string | null>(null);
  const [offload, setOffload] = useState<boolean | null>(null);
  const [limit, setLimit] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (fields: Partial<Network>) => api.patch<Network>(URL, fields),
    onSuccess: (state) => {
      queryClient.setQueryData(KEY, state);
      setUplink(null);
      setOffload(null);
      setLimit(null);
    },
  });
  const data = network.data;
  if (!data) return null;
  const error = save.error ?? network.error;
  const moves = offload ?? data.music_limit_gb !== null;
  const limitText = limit ?? text(data.music_limit_gb ?? FIRST_LIMIT_GB);
  const changed = uplink !== null || offload !== null || limit !== null;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    save.mutate({
      ...(uplink !== null && { uplink_mbit: number(uplink) }),
      ...((offload !== null || limit !== null) && { music_limit_gb: moves ? number(limitText) : null }),
    });
  }

  return (
    <section className="space-y-3">
      <GroupHead title={t("title")} />
      <form onSubmit={handleSubmit} className="card rows">
        <div className="space-y-3 text-sm">
          <Field id="server-uplink" label={t("uplink")} hint={t("uplinkHint")} min={0.5} value={uplink ?? text(data.uplink_mbit)} onChange={setUplink} />
          {data.listeners > 0 && (
            <p className="tabular-nums">
              {t(data.listeners === 1 ? "nowOne" : "now", { count: data.listeners, mbit: data.reserved_mbit.toLocaleString(locale) })}
            </p>
          )}
        </div>
        <SwitchRow
          title={t("offload")}
          hint={t("offloadHint")}
          checked={moves}
          onChange={setOffload}
          below={
            <div className="space-y-3 text-sm">
              {moves && <Field id="server-music-limit" label={t("limit")} min={1} required value={limitText} onChange={setLimit} />}
              <details className="text-text-muted">
                <summary className="w-fit font-medium pointer-coarse:py-2">{t("offloadMore")}</summary>
                <p className="mt-1.5">{t("offloadDetails")}</p>
              </details>
            </div>
          }
        />
        <div className="space-y-3">
          {error && (
            <p className="text-sm text-danger" role="alert">
              {errorMessage(error, locale)}
            </p>
          )}
          <Button type="submit" variant={changed ? "primary" : "secondary"} disabled={!connected || save.isPending || !changed}>
            {t("save")}
          </Button>
        </div>
      </form>
    </section>
  );
}

interface FieldProps {
  id: string;
  label: string;
  hint?: string;
  min: number;
  required?: boolean;
  value: string;
  onChange: (value: string) => void;
}

function Field({ id, label, hint, min, required = false, value, onChange }: FieldProps) {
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
        required={required}
        className="field mt-1.5 max-w-40"
        value={value}
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        onChange={(event) => onChange(event.target.value)}
      />
      {hint !== undefined && (
        <p id={`${id}-hint`} className="mt-1 text-text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}
