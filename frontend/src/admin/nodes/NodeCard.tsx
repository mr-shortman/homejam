/** One node: whether it is well, what its backup does, and the buttons for it. */
import { useState } from "react";
import { ChevronDown, KeyRound, Pause, Pencil, Play, Trash2, TriangleAlert, Upload, X } from "lucide-react";
import { defineMessages, useLocale, useT } from "../../i18n";
import { formatBytes, formatDuration, formatRelative } from "../../lib/format";
import type { BackupNode, CurrentBackup } from "../../lib/types";
import { Button, IconButton } from "../../ui/Button";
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
    edit: "Change {name}",
    renew: "New token for {name}",
    remove: "Remove {name}",
    lastBackup: "Last complete backup {when}",
    noBackup: "No complete backup yet",
    pausedSince: "Backups paused {when}",
    pausedPart: "What is already there stays, and it goes on from there.",
    queued: "Waits for its turn",
    queuedOffline: "Begins when the node is online again",
    stopping: "Stopping…",
    amount: "{done} of {total}",
    files: "{done} of {total} files",
    speed: "{speed}/s",
    left: "{time} left",
    backUp: "Back up now",
    pause: "Pause",
    resume: "Go on",
    cancel: "Cancel",
    details: "Speed and history",
  },
  de: {
    here: "beim Server",
    online: "Online",
    lastSeen: "Zuletzt gesehen {when}",
    neverSeen: "Noch nie verbunden",
    free: "{free} von {total} frei",
    noStorage: "Kein Ordner für Backups",
    edit: "{name} ändern",
    renew: "Neuer Token für {name}",
    remove: "{name} entfernen",
    lastBackup: "Letztes vollständiges Backup {when}",
    noBackup: "Noch kein vollständiges Backup",
    pausedSince: "Backups pausiert {when}",
    pausedPart: "Was schon da ist, bleibt. Danach geht es dort weiter.",
    queued: "Wartet, bis es dran ist",
    queuedOffline: "Beginnt, sobald die Node wieder online ist",
    stopping: "Wird angehalten…",
    amount: "{done} von {total}",
    files: "{done} von {total} Dateien",
    speed: "{speed}/s",
    left: "noch {time}",
    backUp: "Jetzt sichern",
    pause: "Pause",
    resume: "Fortsetzen",
    cancel: "Abbrechen",
    details: "Tempo und Verlauf",
  },
});

export type BackupAction = "start" | "pause" | "cancel";

interface NodeCardProps {
  node: BackupNode;
  canBackUp: boolean;
  busy: boolean;
  onControl: (action: BackupAction) => void;
  onEdit: () => void;
  onRenew: () => void;
  onDelete: () => void;
}

export function NodeCard({ node, canBackUp, busy, onControl, onEdit, onRenew, onDelete }: NodeCardProps) {
  const t = useT(messages);
  const tProblem = useT(problemMessages);
  const tBackup = useT(backupMessages);
  const locale = useLocale((state) => state.locale);
  const [open, setOpen] = useState(false);
  const { current, storage, last_run: last } = node;
  const paused = node.paused_at !== null;
  const stoppable = current !== null || node.queued;
  const facts = [
    node.place || t("here"),
    storage !== null
      ? t("free", { free: formatBytes(storage.free_bytes), total: formatBytes(storage.total_bytes) })
      : node.online && !node.problems.includes("storage_gone") && t("noStorage"),
  ].filter(Boolean);

  return (
    <li className="space-y-3 rounded-2xl bg-surface-raised px-4 py-3">
      <div className="flex items-start gap-1">
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{node.name}</div>
          <div className="text-xs text-text-muted">
            <span className={node.online ? "text-accent" : ""}>
              {node.online
                ? t("online")
                : node.last_seen_at !== null
                  ? t("lastSeen", { when: formatRelative(node.last_seen_at, locale) })
                  : t("neverSeen")}
            </span>
            {` · ${facts.join(" · ")}`}
          </div>
        </div>
        <IconButton label={t("edit", { name: node.name })} size="sm" onClick={onEdit}>
          <Pencil size={16} aria-hidden="true" />
        </IconButton>
        <IconButton label={t("renew", { name: node.name })} size="sm" onClick={onRenew}>
          <KeyRound size={16} aria-hidden="true" />
        </IconButton>
        <IconButton label={t("remove", { name: node.name })} size="sm" onClick={onDelete}>
          <Trash2 size={16} aria-hidden="true" />
        </IconButton>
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

      {current !== null ? (
        <Progress current={current} />
      ) : (
        <div className="text-sm">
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
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {!stoppable && canBackUp && (storage !== null || paused) && (
          <Button size="sm" variant={paused ? "primary" : "secondary"} disabled={busy} onClick={() => onControl("start")}>
            {paused ? <Play size={14} aria-hidden="true" /> : <Upload size={14} aria-hidden="true" />}
            {t(paused ? "resume" : "backUp")}
          </Button>
        )}
        {!paused && canBackUp && storage !== null && (
          <Button size="sm" disabled={busy || current?.stopping} onClick={() => onControl("pause")}>
            <Pause size={14} aria-hidden="true" />
            {t("pause")}
          </Button>
        )}
        {stoppable && (
          <Button size="sm" disabled={busy || current?.stopping} onClick={() => onControl("cancel")}>
            <X size={14} aria-hidden="true" />
            {t("cancel")}
          </Button>
        )}
        {node.last_seen_at !== null && (
          <Button size="sm" variant="ghost" className="ml-auto" aria-expanded={open} onClick={() => setOpen(!open)}>
            {t("details")}
            <ChevronDown size={16} aria-hidden="true" className={`transition ${open ? "rotate-180" : ""}`} />
          </Button>
        )}
      </div>
      {open && <NodeDetails node={node} />}
    </li>
  );
}

function Progress({ current }: { current: CurrentBackup }) {
  const t = useT(messages);
  const tBackup = useT(backupMessages);
  const locale = useLocale((state) => state.locale);
  const uploading = current.phase === "upload" && current.bytes_total > 0;
  const percent = uploading ? Math.min(100, (current.bytes_done / current.bytes_total) * 100) : null;
  const count = (value: number) => value.toLocaleString(locale);
  const facts = [
    uploading && t("amount", { done: formatBytes(current.bytes_done), total: formatBytes(current.bytes_total) }),
    uploading && t("files", { done: count(current.files_done), total: count(current.files_total) }),
    current.bytes_per_s !== null && t("speed", { speed: formatBytes(current.bytes_per_s) }),
    uploading && current.seconds_left !== null && t("left", { time: formatDuration(current.seconds_left) }),
  ].filter(Boolean);
  const label = current.stopping ? t("stopping") : tBackup(current.phase);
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
