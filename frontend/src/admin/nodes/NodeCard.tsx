/** One node: whether it is well, what its backup does, and the buttons for it. */
import { useState, type ReactNode } from "react";
import {
  ArrowDownToLine,
  ChevronDown,
  DatabaseBackup,
  KeyRound,
  MoreHorizontal,
  Music,
  Pause,
  Pencil,
  Play,
  Send,
  Trash2,
  TriangleAlert,
  Upload,
  X,
  type LucideIcon,
} from "lucide-react";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { formatBytes, formatDateTime, formatDuration, formatRelative } from "../../lib/format";
import type { BackupNode, CurrentBackup, MusicLoad } from "../../lib/types";
import { Button, IconButton } from "../../ui/Button";
import { Menu } from "../../ui/Menu";
import { backupMessages, errorKey, problemMessages } from "./messages";
import { NodeDetails } from "./NodeDetails";

const messages = defineMessages({
  en: {
    here: "at the server",
    online: "Online",
    lastSeen: "Last seen {when}",
    neverSeen: "Never connected",
    free: "{free} of {total} free",
    noStorage: "No folder for backups",
    loads: "Loads music · {count} songs in 24 hours",
    loadsOne: "Loads music · 1 song in 24 hours",
    loadsNow: "loading {count} now",
    loadsBlocked: "YouTube blocks its line until {when}. The others go on loading.",
    loadsResting: "Loads no music for some minutes, because it did not answer. The others go on loading.",
    loadsOff: "Loads no music",
    loadsRefused: "Loads no music: LOAD_MUSIC is not true on the node.",
    songs: "{count} songs · {size}",
    songsWaiting: "{count} to come ({size})",
    songsDisk: "This much is faster on a disk: ./setup.sh disk-for-node on the server, then ./setup.sh fill-node on the node.",
    songsLeaving: "Is being emptied: {count} songs still come back.",
    songsEmpty: "Emptied. You can remove it now.",
    keep: "Keep this node",
    songsLibrary: "from the folder of another server",
    songsRefused: "Keeps no songs that can be played: KEEP_MUSIC is not set on the node.",
    songsOff: "Gets no songs",
    songsProblem: "The folder for the songs cannot be used.",
    reach_ok: "Sends songs directly to listeners",
    listeners: "{count} listening",
    reach_no_answer: "Listeners cannot reach it: {url} does not answer from outside. Songs come from the server.",
    reach_wrong_answer: "Something else answers at {url}. Songs come from the server.",
    reach_only_ipv6: "{url} can only be reached over IPv6, which not every phone has. Songs come from the server.",
    reach_at_home: "It stands where the server does and shares its line, so songs come from the server.",
    options: "Options for {name}",
    edit: "Change",
    renew: "New token",
    remove: "Remove",
    lastBackup: "Last complete backup {when}",
    noBackup: "No complete backup yet",
    content: "{files} files · {size}",
    pausedSince: "Backups paused {when}",
    pausedPart: "What is already there stays, and it goes on from there.",
    queued: "Waits for its turn",
    queuedOffline: "Begins when the node is online again",
    stopping: "Stopping…",
    amount: "looked through {done} of {total}",
    sent: "{size} transferred",
    files: "{done} of {total} files",
    speed: "{speed}/s",
    left: "{time} left",
    backUp: "Back up now",
    pause: "Pause",
    resume: "Go on",
    cancel: "Cancel",
    details: "Details",
  },
  de: {
    here: "beim Server",
    online: "Online",
    lastSeen: "Zuletzt gesehen {when}",
    neverSeen: "Noch nie verbunden",
    free: "{free} von {total} frei",
    noStorage: "Kein Ordner für Backups",
    loads: "Lädt Musik · {count} Songs in 24 Stunden",
    loadsOne: "Lädt Musik · 1 Song in 24 Stunden",
    loadsNow: "gerade {count}",
    loadsBlocked: "YouTube sperrt ihre Leitung bis {when}. Die anderen laden weiter.",
    loadsResting: "Lädt ein paar Minuten keine Musik, weil sie nicht geantwortet hat. Die anderen laden weiter.",
    loadsOff: "Lädt keine Musik",
    loadsRefused: "Lädt keine Musik: Auf der Node steht LOAD_MUSIC nicht auf true.",
    songs: "{count} Songs · {size}",
    songsWaiting: "{count} kommen noch ({size})",
    songsDisk: "So viel geht auf einer Platte schneller: ./setup.sh disk-for-node auf dem Server, dann ./setup.sh fill-node auf der Node.",
    songsLeaving: "Wird geleert: {count} Songs kommen noch zurück.",
    songsEmpty: "Geleert. Du kannst sie jetzt entfernen.",
    keep: "Node behalten",
    songsLibrary: "aus dem Ordner eines anderen Servers",
    songsRefused: "Bewahrt keine abspielbaren Songs auf: Auf der Node ist KEEP_MUSIC nicht gesetzt.",
    songsOff: "Bekommt keine Songs",
    songsProblem: "Der Ordner für die Songs lässt sich nicht benutzen.",
    reach_ok: "Schickt Songs direkt an die Hörer",
    listeners: "{count} hören gerade",
    reach_no_answer: "Hörer erreichen sie nicht: {url} antwortet von außen nicht. Songs kommen vom Server.",
    reach_wrong_answer: "Unter {url} antwortet etwas anderes. Songs kommen vom Server.",
    reach_only_ipv6: "{url} ist nur über IPv6 erreichbar, und das hat nicht jedes Handy. Songs kommen vom Server.",
    reach_at_home: "Sie steht beim Server und teilt sich seine Leitung, darum kommen Songs vom Server.",
    options: "Optionen für {name}",
    edit: "Ändern",
    renew: "Neuer Token",
    remove: "Entfernen",
    lastBackup: "Letztes vollständiges Backup {when}",
    noBackup: "Noch kein vollständiges Backup",
    content: "{files} Dateien · {size}",
    pausedSince: "Backups pausiert {when}",
    pausedPart: "Was schon da ist, bleibt. Danach geht es dort weiter.",
    queued: "Wartet, bis es dran ist",
    queuedOffline: "Beginnt, sobald die Node wieder online ist",
    stopping: "Wird angehalten…",
    amount: "{done} von {total} durchgesehen",
    sent: "{size} übertragen",
    files: "{done} von {total} Dateien",
    speed: "{speed}/s",
    left: "noch {time}",
    backUp: "Jetzt sichern",
    pause: "Pause",
    resume: "Fortsetzen",
    cancel: "Abbrechen",
    details: "Details",
  },
});

export type BackupAction = "start" | "pause" | "cancel";

interface NodeCardProps {
  node: BackupNode;
  canBackUp: boolean;
  /** A request is on its way, or there is no connection. */
  busy: boolean;
  /** Why the last button did not work. */
  error: Error | null;
  onControl: (action: BackupAction) => void;
  onEdit: () => void;
  onRenew: () => void;
  onDelete: () => void;
  /** It shall not be emptied and removed after all. */
  onKeep: () => void;
  children?: ReactNode;
}

export function NodeCard({ node, canBackUp, busy, error, onControl, onEdit, onRenew, onDelete, onKeep, children }: NodeCardProps) {
  const t = useT(messages);
  const tProblem = useT(problemMessages);
  const tBackup = useT(backupMessages);
  const locale = useLocale((state) => state.locale);
  const [open, setOpen] = useState(false);
  const { current, storage, last_run: last } = node;
  const paused = node.paused_at !== null;
  const stoppable = current !== null || node.queued;
  const controls = canBackUp && (storage !== null || paused || stoppable);
  const dotColor = node.problems.length > 0 ? "bg-danger" : node.online ? "bg-accent" : "bg-surface-hover";
  const facts = [
    node.place || t("here"),
    storage !== null
      ? t("free", { free: formatBytes(storage.free_bytes, locale), total: formatBytes(storage.total_bytes, locale) })
      : node.online && !node.problems.includes("storage_gone") && t("noStorage"),
  ].filter(Boolean);

  return (
    <li className="card space-y-3">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h3 className="flex items-center gap-2.5 font-semibold">
            <span aria-hidden="true" className={`size-2.5 shrink-0 rounded-full ${dotColor}`} />
            <span className="truncate">{node.name}</span>
          </h3>
          <p className="mt-0.5 text-sm text-text-muted wrap-anywhere">
            <span className={node.online ? "text-accent" : ""}>
              {node.online
                ? t("online")
                : node.last_seen_at !== null
                  ? t("lastSeen", { when: formatRelative(node.last_seen_at, locale) })
                  : t("neverSeen")}
            </span>
            {` · ${facts.join(" · ")}`}
          </p>
        </div>
        <Menu
          header={<p className="font-semibold">{node.name}</p>}
          trigger={(props) => (
            <IconButton label={t("options", { name: node.name })} size="sm" {...props}>
              <MoreHorizontal size={20} aria-hidden="true" />
            </IconButton>
          )}
          items={[
            { label: t("edit"), icon: <Pencil size={18} aria-hidden="true" />, onSelect: onEdit },
            { label: t("renew"), icon: <KeyRound size={18} aria-hidden="true" />, onSelect: onRenew },
            { separator: true },
            { label: t("remove"), icon: <Trash2 size={18} aria-hidden="true" />, onSelect: onDelete, danger: true },
          ]}
        />
      </div>
      {node.problems.length > 0 && (
        <ul className="space-y-1 text-sm text-danger">
          {node.problems.map((problem) => (
            <li key={problem} className="flex gap-2">
              <TriangleAlert size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
              <span>
                {tProblem(problem)}
                {problem === "backup_failed" && last !== null && ` ${tBackup(errorKey(last.error_code))}`}
              </span>
            </li>
          ))}
        </ul>
      )}
      {node.online && (
        <div className="space-y-1.5 empty:hidden">
          <Load load={node.load} />
          <Songs node={node} />
        </div>
      )}
      {node.leaving && (
        <Button size="sm" className="pointer-coarse:min-h-11" disabled={busy} onClick={onKeep}>
          {t("keep")}
        </Button>
      )}

      {/* The height of the progress is always there: the buttons below must not move away under a finger. */}
      <div className={controls ? "min-h-17 sm:min-h-12" : ""}>
        {current !== null ? (
          <Progress current={current} />
        ) : (
          <div className="flex gap-2.5 text-sm">
            <DatabaseBackup size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-text-muted" />
            <div>
            <p>
              {node.queued
                ? t(node.online ? "queued" : "queuedOffline")
                : paused
                  ? t("pausedSince", { when: formatRelative(node.paused_at!, locale) })
                  : node.last_backup_at !== null
                    ? t("lastBackup", { when: formatRelative(node.last_backup_at, locale) })
                    : t("noBackup")}
            </p>
            {paused && last?.status === "paused" && <p className="text-text-muted">{t("pausedPart")}</p>}
            {!paused && last?.status === "done" && last.files !== null && last.total_bytes !== null && (
              <p className="text-text-muted tabular-nums">
                {t("content", { files: last.files.toLocaleString(locale), size: formatBytes(last.total_bytes, locale) })}
              </p>
            )}
            </div>
          </div>
        )}
      </div>

      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}

      {/* Every button keeps its place. Otherwise a double click on "Back up now" would also hit "Pause". */}
      <div className="grid grid-cols-2 gap-2 sm:flex sm:items-center">
        {controls && (
          <>
            <Button
              size="sm"
              className="sm:min-w-38 pointer-coarse:min-h-11"
              variant={paused ? "primary" : "secondary"}
              disabled={busy || stoppable}
              onClick={() => onControl("start")}
            >
              {paused ? <Play size={14} aria-hidden="true" /> : <Upload size={14} aria-hidden="true" />}
              {t(paused ? "resume" : "backUp")}
            </Button>
            <Button
              size="sm"
              className="pointer-coarse:min-h-11"
              disabled={busy || paused || current?.stopping}
              onClick={() => onControl("pause")}
            >
              <Pause size={14} aria-hidden="true" />
              {t("pause")}
            </Button>
          </>
        )}
        {stoppable && (
          <Button
            size="sm"
            className="pointer-coarse:min-h-11"
            disabled={busy || current?.stopping}
            onClick={() => onControl("cancel")}
          >
            <X size={14} aria-hidden="true" />
            {t("cancel")}
          </Button>
        )}
        {node.last_seen_at !== null && (
          <Button size="sm" variant="ghost" className="max-sm:col-start-2 sm:ml-auto pointer-coarse:min-h-11" aria-expanded={open} onClick={() => setOpen(!open)}>
            {t("details")}
            <ChevronDown size={16} aria-hidden="true" className={`transition ${open ? "rotate-180" : ""}`} />
          </Button>
        )}
      </div>
      {children}
      {open && <NodeDetails node={node} />}
    </li>
  );
}

function Load({ load }: { load: MusicLoad }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  // Its problem says it already.
  if (load.state === "failing") return null;
  const count = load.songs_today.toLocaleString(locale);
  const texts: Record<Exclude<MusicLoad["state"], "failing">, string> = {
    ready: [
      load.songs_today === 1 ? t("loadsOne") : t("loads", { count }),
      load.songs_now > 0 && t("loadsNow", { count: load.songs_now }),
    ]
      .filter(Boolean)
      .join(" · "),
    blocked: t("loadsBlocked", { when: load.until !== null ? formatDateTime(load.until, locale) : "" }),
    resting: t("loadsResting"),
    off: t("loadsOff"),
    refused: t("loadsRefused"),
  };
  return <Line icon={ArrowDownToLine}>{texts[load.state]}</Line>;
}

/** A day at 1 MB/s: from here on a walk with a disk is faster than the line of a home. */
const DISK_BYTES = 80 * 1024 ** 3;

/** Copies of songs that can be played, and whether listeners get them from there. */
function Songs({ node }: { node: BackupNode }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const { music } = node;
  // An older node, or one that only keeps backups.
  if (music === null) return null;
  const count = (value: number) => value.toLocaleString(locale);
  const size = (bytes: number) => formatBytes(bytes, locale);
  const lines: string[] = [];
  if (node.leaving) lines.push(music.waiting > 0 ? t("songsLeaving", { count: count(music.waiting) }) : t("songsEmpty"));
  else if (music.problem !== null) lines.push(t("songsProblem"));
  else if (music.takes === null && !music.library) lines.push(t("songsRefused"));
  else {
    const facts = [
      music.songs > 0 && t("songs", { count: count(music.songs), size: size(music.bytes) }),
      music.library && music.songs > 0 && t("songsLibrary"),
      music.waiting > 0 && t("songsWaiting", { count: count(music.waiting), size: size(music.waiting_bytes) }),
      music.songs === 0 && !node.keeps_music && t("songsOff"),
    ].filter(Boolean);
    if (facts.length > 0) lines.push(facts.join(" · "));
    if (music.waiting_bytes >= DISK_BYTES) lines.push(t("songsDisk"));
  }
  let reach: string | null = null;
  if (music.reach === "ok") {
    reach = [t("reach_ok"), music.listeners > 0 && t("listeners", { count: count(music.listeners) })].filter(Boolean).join(" · ");
  } else if (music.url !== null && music.reach !== "off" && music.reach !== "unknown") {
    reach = t(`reach_${music.reach}`, { url: music.url });
  }
  return (
    <>
      {lines.map((line) => (
        <Line key={line} icon={Music}>
          {line}
        </Line>
      ))}
      {reach !== null && <Line icon={Send}>{reach}</Line>}
    </>
  );
}

/** One thing that the node does, and how it goes. */
function Line({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <div className="flex gap-2.5 text-sm">
      <Icon size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-text-muted" />
      <p className="min-w-0 tabular-nums wrap-anywhere">{children}</p>
    </div>
  );
}

function Progress({ current }: { current: CurrentBackup }) {
  const t = useT(messages);
  const tBackup = useT(backupMessages);
  const locale = useLocale((state) => state.locale);
  const counted = current.phase === "upload" && current.bytes_total > 0;
  // restic is through with the files long before a slow line has sent them. How long that takes nobody knows.
  const rest = counted && current.bytes_done >= current.bytes_total;
  const percent = counted && !rest ? Math.min(99, (current.bytes_done / current.bytes_total) * 100) : null;
  const count = (value: number) => value.toLocaleString(locale);
  const size = (bytes: number) => formatBytes(bytes, locale);
  const facts = [
    counted && !rest && t("amount", { done: size(current.bytes_done), total: size(current.bytes_total) }),
    counted && !rest && t("files", { done: count(current.files_done), total: count(current.files_total) }),
    counted && t("sent", { size: size(current.moved_bytes) }),
    current.bytes_per_s !== null && t("speed", { speed: size(current.bytes_per_s) }),
    counted && !rest && current.seconds_left !== null && t("left", { time: formatDuration(current.seconds_left) }),
  ].filter(Boolean);
  const label = current.stopping ? t("stopping") : tBackup(rest ? "uploadRest" : current.phase);
  return (
    <div className="text-sm">
      <div className="flex justify-between gap-4">
        <span className="font-medium">{label}</span>
        {percent !== null && <span className="tabular-nums">{Math.floor(percent)} %</span>}
      </div>
      <div
        className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-hover"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent === null ? undefined : Math.floor(percent)}
      >
        <div
          className={`h-full rounded-full bg-accent ${percent === null ? "w-1/3 motion-safe:animate-pulse" : ""}`}
          style={percent === null ? undefined : { width: `${percent}%` }}
        />
      </div>
      <p className="mt-1 text-xs text-text-muted tabular-nums">{facts.join(" · ")}</p>
    </div>
  );
}
