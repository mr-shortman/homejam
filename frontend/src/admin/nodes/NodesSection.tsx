/** Admin area → nodes: small programs elsewhere that keep encrypted backups and load music, how they are and what they do. */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldAlert, ShieldCheck } from "lucide-react";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api, ApiError } from "../../lib/api";
import { useConnection } from "../../lib/connection";
import { formatDateTime } from "../../lib/format";
import type { BackupNode, BackupNodes } from "../../lib/types";
import { SetupFile } from "../../settings/SetupFile";
import { Button } from "../../ui/Button";
import { ConfirmDialog, Dialog, DialogFooter } from "../../ui/Dialog";
import { GroupHead } from "../../ui/Setting";
import { BackupKey } from "./BackupKey";
import { NetworkCard } from "./NetworkCard";
import { NodeCard, type BackupAction } from "./NodeCard";
import { NODES_KEY, useNodes } from "./useNodes";

const messages = defineMessages({
  en: {
    heading: "Nodes",
    none: "None yet.",
    backups: "Backups",
    intro: "A node is a small program on another computer, at home or with friends. Every night it gets an encrypted copy of everything, which it cannot read. If you like, it also loads music and sends songs directly to the listeners, so that not everything goes over the line of the server. It needs no open port for backups.",
    shared: "Songs in the last 24 hours: {own} by the server, {nodes} by nodes.",
    blocked: "YouTube blocks the line of the server until {when}. The nodes go on loading.",
    blockedAll: "YouTube blocks the line of the server until {when}.",
    noCopy: "There is no backup on a node yet.",
    copyHere: "1 complete copy, at the same place as the server. A fire or a thief would get both.",
    copiesHere: "{copies} complete copies, all at the same place as the server. A fire or a thief would get all of them.",
    copyAway: "1 complete copy, away from the server.",
    copiesAway: "{copies} complete copies, in {places} places away from the server.",
    copiesAwayOne: "{copies} complete copies, in one place away from the server.",
    copiesMixed: "{copies} complete copies, {away} of them away from the server.",
    tokenFor: "Setting up {name}",
    daily: "Daily backup at",
    next: "Next one: {when}",
    noRestic: "restic is missing on the server, so there are no backups. The Docker image contains it.",
    add: "Add node",
    addTitle: "Add node",
    editTitle: "Change node",
    name: "Name of the node",
    defaultName: "Backup",
    place: "Place",
    placeHint: "For example “Parents”. Leave it empty when it stands where the server does: then it shares its internet line, and YouTube counts both together.",
    loads: "Loads music for the server",
    loadsHint: "Songs and searches also go over its line. It sees what is loaded, but not for whom.",
    keeps: "Keeps songs that can be played",
    keepsHint: "Ordinary files with readable names, except private songs. What the server loses comes back from there. Whoever runs the node sets the space and can listen to them.",
    delivers: "Sends songs directly to listeners",
    deliversHint: "Needs an address with HTTPS that can be reached from outside (NODE_PUBLIC_URL). The node sees the addresses of the listeners, but not who they are.",
    inBackup: "Songs also in the encrypted backup",
    inBackupHint: "Off: songs that a node keeps in a form that can be played are left out, which saves space. Private songs and uploads that nodes only have in another format are always in the backup.",
    limit: "Highest upload speed (Mbit/s)",
    limitHint: "Leaves room for the music on a slow line. Empty: no limit.",
    save: "Save",
    cancel: "Cancel",
    step1: "Choose a computer with Docker that is always on, with a disk with enough space.",
    step2: "Save this file there as compose.node.yaml and set the folder for the backups. It has to exist and belong to the user 1000. LOAD_MUSIC: \"false\" keeps the node from loading music.",
    step3: "Start it: docker compose -f compose.node.yaml up -d",
    step4: "After a few seconds the node is online here. The first backup begins when you have confirmed that the key is stored.",
    deleteTitle: "Remove {name}?",
    deleteMessage: "It gets no more backups and can no longer connect. The backups on it stay until you delete them there.",
    deleteConfirm: "Remove",
    emptyTitle: "{count} songs are only on {name}",
    emptyMessage: "They would be lost. The node can be emptied first: then these songs come back to the server, and you can remove it afterwards. Until then you can still decide to keep it.",
    emptyConfirm: "Empty it first",
    renewTitle: "New token for {name}?",
    renewMessage: "The node can only connect again when it has the new token. Its backups stay.",
    renewConfirm: "Make a new token",
  },
  de: {
    heading: "Nodes",
    none: "Noch keine.",
    backups: "Backups",
    intro: "Eine Node ist ein kleines Programm auf einem anderen Rechner, bei dir oder bei Freunden. Jede Nacht bekommt sie eine verschlüsselte Kopie von allem, die sie nicht lesen kann. Auf Wunsch lädt sie auch Musik und schickt Songs direkt an die Hörer, damit nicht alles über die Leitung des Servers geht. Für Backups braucht sie keinen offenen Port.",
    shared: "Songs in den letzten 24 Stunden: {own} vom Server, {nodes} von Nodes.",
    blocked: "YouTube sperrt die Leitung des Servers bis {when}. Die Nodes laden weiter.",
    blockedAll: "YouTube sperrt die Leitung des Servers bis {when}.",
    noCopy: "Noch liegt auf keiner Node ein Backup.",
    copyHere: "1 vollständige Kopie, am selben Ort wie der Server. Ein Brand oder Einbruch träfe beide.",
    copiesHere: "{copies} vollständige Kopien, alle am selben Ort wie der Server. Ein Brand oder Einbruch träfe alle.",
    copyAway: "1 vollständige Kopie, außer Haus.",
    copiesAway: "{copies} vollständige Kopien, außer Haus an {places} Orten.",
    copiesAwayOne: "{copies} vollständige Kopien, außer Haus an einem Ort.",
    copiesMixed: "{copies} vollständige Kopien, davon {away} außer Haus.",
    tokenFor: "{name} einrichten",
    daily: "Tägliches Backup um",
    next: "Das nächste: {when}",
    noRestic: "Auf dem Server fehlt restic, darum gibt es keine Backups. Das Docker-Image enthält es.",
    add: "Node hinzufügen",
    addTitle: "Node hinzufügen",
    editTitle: "Node ändern",
    name: "Name der Node",
    defaultName: "Backup",
    place: "Ort",
    placeHint: "Zum Beispiel „Eltern“. Lass ihn leer, wenn sie dort steht, wo der Server steht: Dann teilt sie sich seine Internetleitung, und YouTube zählt beide zusammen.",
    loads: "Lädt Musik für den Server",
    loadsHint: "Songs und Suchen gehen auch über ihre Leitung. Sie sieht, was geladen wird, aber nicht für wen.",
    keeps: "Bewahrt abspielbare Songs auf",
    keepsHint: "Normale Dateien mit lesbaren Namen, außer privaten Songs. Was dem Server verloren geht, kommt von dort zurück. Wer die Node betreibt, bestimmt den Platz und kann sie anhören.",
    delivers: "Schickt Songs direkt an die Hörer",
    deliversHint: "Braucht eine Adresse mit HTTPS, die von außen erreichbar ist (NODE_PUBLIC_URL). Die Node sieht die Adressen der Hörer, aber nicht, wer sie sind.",
    inBackup: "Songs auch im verschlüsselten Backup",
    inBackupHint: "Aus: Songs, die eine Node abspielbar aufbewahrt, bleiben draußen. Das spart Platz. Private Songs und Uploads, die Nodes nur in einem anderen Format haben, sind immer im Backup.",
    limit: "Maximale Upload-Geschwindigkeit (Mbit/s)",
    limitHint: "Lässt an einer langsamen Leitung Platz für die Musik. Leer: keine Grenze.",
    save: "Speichern",
    cancel: "Abbrechen",
    step1: "Nimm einen Rechner mit Docker, der immer an ist, und eine Platte mit genug Platz.",
    step2: "Speichere diese Datei dort als compose.node.yaml und trage den Ordner für die Backups ein. Er muss existieren und dem Benutzer 1000 gehören. Mit LOAD_MUSIC: \"false\" lädt die Node keine Musik.",
    step3: "Starte sie: docker compose -f compose.node.yaml up -d",
    step4: "Nach ein paar Sekunden ist die Node hier online. Das erste Backup beginnt, sobald du bestätigt hast, dass der Schlüssel gespeichert ist.",
    deleteTitle: "{name} entfernen?",
    deleteMessage: "Sie bekommt keine Backups mehr und kann sich nicht mehr verbinden. Die Backups auf ihr bleiben, bis du sie dort löschst.",
    deleteConfirm: "Entfernen",
    emptyTitle: "{count} Songs liegen nur auf {name}",
    emptyMessage: "Sie wären verloren. Die Node lässt sich vorher leeren: Dann kommen diese Songs zum Server zurück, und du kannst sie danach entfernen. Bis dahin kannst du dich noch umentscheiden.",
    emptyConfirm: "Zuerst leeren",
    renewTitle: "Neuer Token für {name}?",
    renewMessage: "Die Node kann sich erst wieder verbinden, wenn sie den neuen Token hat. Ihre Backups bleiben.",
    renewConfirm: "Neuen Token machen",
  },
});

const STEP_KEYS = ["step1", "step2", "step3", "step4"] as const;

type NodeFields = {
  name: string;
  place: string;
  loads_music: boolean;
  keeps_music: boolean;
  delivers: boolean;
  songs_in_backup?: boolean;
  limit_mbit?: number | null;
};

export function nodeComposeFile(serverUrl: string, token: string): string {
  return `services:
  node:
    image: ghcr.io/mr-shortman/homejam-node:latest
    restart: unless-stopped
    environment:
      SERVER_URL: ${serverUrl}
      NODE_TOKEN: ${token}
      BACKUP_FOLDER: /backup
      # Songs and searches of the server also go over the line of this computer.
      LOAD_MUSIC: "true"
      # Songs that can be played, next to the backups: "all", "own" (only files of the users) or "false".
      KEEP_MUSIC: "all"
      # BACKUP_MAX_GB: 200
      # MUSIC_MAX_GB: 200
    volumes:
      - type: bind
        source: /mnt/disk/homejam-backup
        target: /backup
        bind:
          create_host_path: false
    read_only: true
    tmpfs:
      - /tmp:size=512m
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
`;
}

export function NodesSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const nodes = useNodes({ live: true });
  const connected = useConnection((state) => state.online);
  const [created, setCreated] = useState<{ id: number; token: string } | null>(null);
  const [editing, setEditing] = useState<BackupNode | "new" | null>(null);
  const [question, setQuestion] = useState<{ node: BackupNode; about: "delete" | "renew" } | null>(null);
  const [full, setFull] = useState<{ node: BackupNode; songs: number } | null>(null);
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["nodes"] });

  const change = useMutation({
    mutationFn: (request: () => Promise<BackupNodes>) => request(),
    onSuccess: (data) => queryClient.setQueryData(NODES_KEY, data),
  });
  const control = useMutation({
    mutationFn: ({ id, action }: { id: number; action: BackupAction }) =>
      api.post<BackupNodes>(`/api/nodes/${id}/backup/${action}`),
    onSuccess: (data) => queryClient.setQueryData(NODES_KEY, data),
    onSettled: refresh,
  });
  const makeToken = useMutation({
    mutationFn: (request: () => Promise<{ id: number; token: string }>) => request(),
    onSuccess: (node) => {
      setCreated(node);
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: ({ id }: BackupNode) => api.delete<void>(`/api/nodes/${id}`),
    onError: (error, node) => {
      if (error instanceof ApiError && error.code === "node_has_only_copies") {
        setFull({ node, songs: Number(error.details.songs ?? 0) });
      }
    },
    onSuccess: (_, { id }) => {
      setCreated((current) => (current?.id === id ? null : current));
      refresh();
    },
  });

  const error = [change, makeToken, remove].find((request) => request.isError)?.error ?? nodes.error;
  const data = nodes.data;
  const list = data?.nodes ?? [];

  function copies({ copies: count, away, places }: BackupNodes): string {
    if (count === 0) return t("noCopy");
    if (away === 0) return count === 1 ? t("copyHere") : t("copiesHere", { copies: count });
    if (count === 1) return t("copyAway");
    if (away < count) return t("copiesMixed", { copies: count, away });
    return places === 1 ? t("copiesAwayOne", { copies: count }) : t("copiesAway", { copies: count, places });
  }

  return (
    <section className="space-y-9">
      <p className="text-sm text-text-muted">{t("intro")}</p>
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      {data && list.length > 0 && (
        <div className="space-y-3">
          <GroupHead title={t("backups")} />
          {!data.available && <p className="text-sm text-danger">{t("noRestic")}</p>}
          {data.key !== "saved" && <BackupKey state={data.key} />}
          <div className="card rows text-sm">
            <div className="flex gap-3">
              {data.away > 0 ? (
                <ShieldCheck size={20} aria-hidden="true" className="shrink-0 text-accent" />
              ) : (
                <ShieldAlert size={20} aria-hidden="true" className="shrink-0 text-warning" />
              )}
              <p className="font-medium">{copies(data)}</p>
            </div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <label htmlFor="node-backup-hour">{t("daily")}</label>
              <HourSelect
                hour={data.hour}
                disabled={change.isPending || !connected}
                onChange={(hour) => change.mutate(() => api.patch<BackupNodes>("/api/node-backups", { hour }))}
              />
              {data.key === "saved" && (
                <span className="text-text-muted">{t("next", { when: formatDateTime(data.next_at, locale) })}</span>
              )}
            </div>
          </div>
          {data.key === "saved" && <BackupKey state={data.key} />}
        </div>
      )}
      <div className="space-y-3">
        <GroupHead
          title={t("heading")}
          action={
            <Button
              variant={list.length === 0 ? "primary" : "secondary"}
              size="sm"
              className="pointer-coarse:min-h-11"
              disabled={!connected}
              onClick={() => setEditing("new")}
            >
              <Plus size={16} aria-hidden="true" />
              {t("add")}
            </Button>
          }
        />
        {data && list.length === 0 && <p className="text-sm text-text-muted">{t("none")}</p>}
        {data && <Shared data={data} />}
        <ul className="space-y-3">
          {list.map((node) => (
            <NodeCard
              key={node.id}
              node={node}
              canBackUp={data?.key === "saved" && data.available}
              busy={control.isPending || change.isPending || !connected}
              error={control.isError && control.variables.id === node.id ? control.error : null}
              onControl={(action) => control.mutate({ id: node.id, action })}
              onEdit={() => setEditing(node)}
              onRenew={() => setQuestion({ node, about: "renew" })}
              onDelete={() => setQuestion({ node, about: "delete" })}
              onKeep={() => change.mutate(() => api.patch<BackupNodes>(`/api/nodes/${node.id}`, { leaving: false }))}
            >
              {created?.id === node.id && <NodeSetup key={created.token} title={t("tokenFor", { name: node.name })} token={created.token} />}
            </NodeCard>
          ))}
        </ul>
      </div>
      {list.length > 0 && <NetworkCard connected={connected} />}

      {editing !== null && (
        <NodeDialog
          node={editing === "new" ? null : editing}
          onSave={async (fields) => {
            if (editing === "new") {
              setCreated(await api.post<{ id: number; token: string }>("/api/nodes", fields));
              await queryClient.invalidateQueries({ queryKey: ["nodes"] });
            } else {
              queryClient.setQueryData(NODES_KEY, await api.patch<BackupNodes>(`/api/nodes/${editing.id}`, fields));
            }
          }}
          onClose={() => setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={question !== null}
        title={t(question?.about === "renew" ? "renewTitle" : "deleteTitle", { name: question?.node.name ?? "" })}
        message={t(question?.about === "renew" ? "renewMessage" : "deleteMessage")}
        confirmLabel={t(question?.about === "renew" ? "renewConfirm" : "deleteConfirm")}
        danger
        onConfirm={() => {
          if (question === null) return;
          const { id } = question.node;
          if (question.about === "delete") remove.mutate(question.node);
          else makeToken.mutate(() => api.post<{ id: number; token: string }>(`/api/nodes/${id}/token`));
        }}
        onClose={() => setQuestion(null)}
      />
      <ConfirmDialog
        open={full !== null}
        title={t("emptyTitle", { count: full?.songs.toLocaleString(locale) ?? "", name: full?.node.name ?? "" })}
        message={t("emptyMessage")}
        confirmLabel={t("emptyConfirm")}
        onConfirm={() => {
          if (full === null) return;
          const { id } = full.node;
          remove.reset();
          change.mutate(() => api.patch<BackupNodes>(`/api/nodes/${id}`, { leaving: true }));
        }}
        onClose={() => setFull(null)}
      />
    </section>
  );
}

/** Who loads the music. Without nodes that help there is nothing to share. */
function Shared({ data }: { data: BackupNodes }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const helping = data.nodes.filter((node) => node.load.state !== "off" && node.load.state !== "refused");
  const { load } = data;
  const byNodes = data.nodes.reduce((sum, node) => sum + node.load.songs_today, 0);
  if (helping.length === 0 && byNodes === 0) return null;
  const count = (value: number) => value.toLocaleString(locale);
  const goesOn = helping.some((node) => node.online && node.load.state === "ready" && node.place !== "");
  return (
    <div className="text-sm">
      <p className="text-text-muted tabular-nums">{t("shared", { own: count(load.songs_today), nodes: count(byNodes) })}</p>
      {load.state === "blocked" && load.until !== null && (
        <p className="text-text-muted">{t(goesOn ? "blocked" : "blockedAll", { when: formatDateTime(load.until, locale) })}</p>
      )}
    </div>
  );
}

/** Token and file, in the card of the node they belong to. */
function NodeSetup({ title, token }: { title: string; token: string }) {
  const t = useT(messages);
  const start = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    start.current?.scrollIntoView({ block: "center" });
    start.current?.focus({ preventScroll: true });
  }, []);
  return (
    <div className="space-y-2">
      <h3 ref={start} tabIndex={-1} className="text-sm font-semibold wrap-anywhere outline-none">
        {title}
      </h3>
      <SetupFile
        id="admin-node"
        token={token}
        steps={STEP_KEYS.map((key) => t(key))}
        fileName="compose.node.yaml"
        content={nodeComposeFile(window.location.origin, token)}
      />
    </div>
  );
}

/** The server counts in UTC, people in the time of their browser. */
function HourSelect({ hour, disabled, onChange }: { hour: number; disabled: boolean; onChange: (hour: number) => void }) {
  const locale = useLocale((state) => state.locale);
  const format = new Intl.DateTimeFormat(locale === "de" ? "de-DE" : "en-US", { timeStyle: "short" });
  const hours = Array.from({ length: 24 }, (_, utc) => {
    const time = new Date();
    time.setUTCHours(utc, 0, 0, 0);
    return { utc, label: format.format(time), minutes: time.getHours() * 60 + time.getMinutes() };
  }).sort((a, b) => a.minutes - b.minutes);
  return (
    <select
      id="node-backup-hour"
      className="field w-auto"
      value={hour}
      disabled={disabled}
      onChange={(event) => onChange(Number(event.target.value))}
    >
      {hours.map(({ utc, label }) => (
        <option key={utc} value={utc}>
          {label}
        </option>
      ))}
    </select>
  );
}

interface ChoiceProps {
  id: string;
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

function Choice({ id, label, hint, checked, onChange }: ChoiceProps) {
  return (
    <div>
      <label className="flex min-h-9 items-center gap-2 text-sm font-medium">
        <input
          type="checkbox"
          checked={checked}
          aria-describedby={`${id}-hint`}
          onChange={(event) => onChange(event.target.checked)}
        />
        {label}
      </label>
      <p id={`${id}-hint`} className="text-sm text-text-muted">
        {hint}
      </p>
    </div>
  );
}

interface NodeDialogProps {
  /** null: a new one. */
  node: BackupNode | null;
  onSave: (fields: NodeFields) => Promise<void>;
  onClose: () => void;
}

function NodeDialog({ node, onSave, onClose }: NodeDialogProps) {
  const t = useT(messages);
  const [name, setName] = useState(node?.name ?? t("defaultName"));
  const [place, setPlace] = useState(node?.place ?? "");
  const [loads, setLoads] = useState(node?.loads_music ?? true);
  const [keeps, setKeeps] = useState(node?.keeps_music ?? true);
  const [delivers, setDelivers] = useState(node?.delivers ?? true);
  const [inBackup, setInBackup] = useState(node?.songs_in_backup ?? true);
  const [limit, setLimit] = useState(node?.limit_mbit?.toString() ?? "");
  const locale = useLocale((state) => state.locale);
  // The dialog stays open with what was typed until the server has it.
  const save = useMutation({ mutationFn: onSave, onSuccess: onClose });

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    const fields: NodeFields = { name: name.trim(), place: place.trim(), loads_music: loads, keeps_music: keeps, delivers };
    if (node !== null) {
      fields.limit_mbit = limit === "" ? null : Number(limit);
      fields.songs_in_backup = inBackup;
    }
    save.mutate(fields);
  }

  return (
    <Dialog open onClose={onClose} title={t(node === null ? "addTitle" : "editTitle")}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="node-name" className="block text-sm font-medium">
            {t("name")}
          </label>
          <input
            id="node-name"
            className="field mt-1.5"
            value={name}
            maxLength={50}
            required
            onChange={(event) => setName(event.target.value)}
          />
        </div>
        <div>
          <label htmlFor="node-place" className="block text-sm font-medium">
            {t("place")}
          </label>
          <input
            id="node-place"
            className="field mt-1.5"
            value={place}
            maxLength={50}
            aria-describedby="node-place-hint"
            onChange={(event) => setPlace(event.target.value)}
          />
          <p id="node-place-hint" className="mt-1 text-sm text-text-muted">
            {t("placeHint")}
          </p>
        </div>
        <Choice id="node-loads" label={t("loads")} hint={t("loadsHint")} checked={loads} onChange={setLoads} />
        <Choice id="node-keeps" label={t("keeps")} hint={t("keepsHint")} checked={keeps} onChange={setKeeps} />
        <Choice id="node-delivers" label={t("delivers")} hint={t("deliversHint")} checked={delivers} onChange={setDelivers} />
        {node !== null && (
          <Choice id="node-in-backup" label={t("inBackup")} hint={t("inBackupHint")} checked={inBackup} onChange={setInBackup} />
        )}
        {node !== null && (
          <div>
            <label htmlFor="node-limit" className="block text-sm font-medium">
              {t("limit")}
            </label>
            <input
              id="node-limit"
              type="number"
              min={1}
              max={100000}
              step={1}
              className="field mt-1.5"
              value={limit}
              aria-describedby="node-limit-hint"
              onChange={(event) => setLimit(event.target.value)}
            />
            <p id="node-limit-hint" className="mt-1 text-sm text-text-muted">
              {t("limitHint")}
            </p>
          </div>
        )}
        {save.isError && (
          <p className="text-sm text-danger" role="alert">
            {errorMessage(save.error, locale)}
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            {t("cancel")}
          </Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>
            {t("save")}
          </Button>
        </DialogFooter>
      </form>
    </Dialog>
  );
}
