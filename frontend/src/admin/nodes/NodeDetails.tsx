/** How fast a node was, and the history of its backups. */
import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../../i18n";
import { errorMessage } from "../../i18n/errors";
import { api } from "../../lib/api";
import { formatBytes, formatDateTime, formatDuration, formatRelative } from "../../lib/format";
import type { BackupNode, BackupRun, NodeSample, NodeSpeeds } from "../../lib/types";
import { Spinner } from "../../ui/Spinner";
import { backupMessages, errorKey } from "./messages";
import { SpeedChart } from "./SpeedChart";

const messages = defineMessages({
  en: {
    speed: "Speed",
    period: "Period",
    day: "24 hours",
    week: "7 days",
    month: "30 days",
    rtt_ms: "Response time",
    up_mbit: "From the node to the server",
    down_mbit: "From the server to the node",
    disk_ms: "Disk answers after",
    disk_mb_s: "Disk reads",
    hint: "Longer periods show the worst value of every part. Nothing is measured during a backup.",
    history: "History",
    none: "No backup yet.",
    took: "took {time}",
    sent: "{added} new of {total}",
    steps: "Steps",
    version: "Version {version}",
    checked: "Last check {when}, everything readable",
    deleted: "{size} are deleted and stay for some weeks, so that nobody can destroy the backups through the server.",
  },
  de: {
    speed: "Tempo",
    period: "Zeitraum",
    day: "24 Stunden",
    week: "7 Tage",
    month: "30 Tage",
    rtt_ms: "Antwortzeit",
    up_mbit: "Von der Node zum Server",
    down_mbit: "Vom Server zur Node",
    disk_ms: "Festplatte antwortet nach",
    disk_mb_s: "Festplatte liest",
    hint: "Längere Zeiträume zeigen den schlechtesten Wert jedes Abschnitts. Während eines Backups wird nicht gemessen.",
    history: "Verlauf",
    none: "Noch kein Backup.",
    took: "hat {time} gedauert",
    sent: "{added} neu von {total}",
    steps: "Schritte",
    version: "Version {version}",
    checked: "Letzte Prüfung {when}, alles lesbar",
    deleted: "{size} sind gelöscht und bleiben noch einige Wochen, damit niemand die Backups über den Server vernichten kann.",
  },
});

const PERIODS = [
  { days: 1, label: "day" },
  { days: 7, label: "week" },
  { days: 30, label: "month" },
] as const;

const CHARTS: Array<{ key: keyof NodeSpeeds; unit: string }> = [
  { key: "rtt_ms", unit: "ms" },
  { key: "up_mbit", unit: "Mbit/s" },
  { key: "down_mbit", unit: "Mbit/s" },
  { key: "disk_ms", unit: "ms" },
  { key: "disk_mb_s", unit: "MB/s" },
];

export function NodeDetails({ node }: { node: BackupNode }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const [days, setDays] = useState<number>(7);
  const samples = useQuery({
    queryKey: ["nodes", node.id, "samples", days],
    // With its period: until the new one is there, the old values stay on their own axis.
    queryFn: async () => ({
      days,
      rows: await api.get<NodeSample[]>(`/api/nodes/${node.id}/samples?days=${days}`),
    }),
    placeholderData: keepPreviousData,
  });
  const runs = useQuery({
    // Every step is a change that is worth another look.
    queryKey: ["nodes", node.id, "runs", node.current?.run_id, node.current?.phase, node.last_run?.id],
    queryFn: () => api.get<BackupRun[]>(`/api/nodes/${node.id}/runs`),
    placeholderData: keepPreviousData,
  });
  const error = samples.error ?? runs.error;
  const deleted = node.storage?.deleted_bytes ?? 0;

  return (
    <div className="space-y-5 pt-1">
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">{t("speed")}</h3>
          <select
            className="field w-auto"
            aria-label={t("period")}
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            {PERIODS.map((period) => (
              <option key={period.days} value={period.days}>
                {t(period.label)}
              </option>
            ))}
          </select>
        </div>
        {samples.data ? (
          <div className={`grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 ${samples.isPlaceholderData ? "opacity-60" : ""}`}>
            {CHARTS.filter(({ key }) => samples.data.rows.some((sample) => sample[key] !== null)).map(({ key, unit }) => (
              <SpeedChart
                key={`${key}-${samples.data.days}`}
                title={t(key)}
                unit={unit}
                days={samples.data.days}
                now={node.speeds[key]}
                points={samples.data.rows.flatMap((sample) =>
                  sample[key] === null ? [] : [{ at: Date.parse(sample.at), value: sample[key] }],
                )}
              />
            ))}
          </div>
        ) : (
          samples.isPending && <Spinner />
        )}
        <p className="text-xs text-text-muted">{t("hint")}</p>
      </div>
      <div className="space-y-2">
        <h3 className="text-sm font-semibold">{t("history")}</h3>
        {runs.data?.length === 0 && <p className="text-sm text-text-muted">{t("none")}</p>}
        <ul className="space-y-2">
          {runs.data?.map((run) => (
            <RunItem key={run.id} run={run} />
          ))}
        </ul>
      </div>
      <div className="space-y-1 text-xs text-text-muted">
        {node.last_check_ok === true && node.last_check_at !== null && (
          <p>{t("checked", { when: formatRelative(node.last_check_at, locale) })}</p>
        )}
        {deleted > 0 && <p>{t("deleted", { size: formatBytes(deleted, locale) })}</p>}
        {node.version !== null && <p>{t("version", { version: node.version })}</p>}
      </div>
    </div>
  );
}

function seconds(start: string, end: string | null): number {
  return ((end === null ? Date.now() : Date.parse(end)) - Date.parse(start)) / 1000;
}

function RunItem({ run }: { run: BackupRun }) {
  const t = useT(messages);
  const tBackup = useT(backupMessages);
  const locale = useLocale((state) => state.locale);
  const facts = [
    run.finished_at !== null && t("took", { time: formatDuration(seconds(run.started_at, run.finished_at)) }),
    run.added_bytes !== null &&
      run.total_bytes !== null &&
      t("sent", { added: formatBytes(run.added_bytes, locale), total: formatBytes(run.total_bytes, locale) }),
  ].filter(Boolean);
  return (
    <li className="text-sm">
      <details>
        <summary className="cursor-pointer pointer-coarse:py-1.5">
          <span className="tabular-nums">{formatDateTime(run.started_at, locale)}</span>
          {" · "}
          <span className={run.status === "failed" ? "text-danger" : "font-medium"}>{tBackup(run.status)}</span>
          {facts.length > 0 && <span className="block pl-4 text-xs text-text-muted">{facts.join(" · ")}</span>}
        </summary>
        <div className="space-y-2 py-2 pl-4 text-xs">
          {run.status === "failed" && <p>{tBackup(errorKey(run.error_code))}</p>}
          {run.unreadable && <p className="text-danger">{tBackup("unreadable")}</p>}
          {run.error_text !== null && (
            <pre className="max-h-40 overflow-auto rounded-xl bg-surface-hover p-2 whitespace-pre-wrap break-all">
              {run.error_text}
            </pre>
          )}
          <ol className="space-y-0.5 text-text-muted" aria-label={t("steps")}>
            {run.steps.map((step, index) => (
              <li key={index} className="flex justify-between gap-4">
                <span>{tBackup(step.phase)}</span>
                <span className="tabular-nums">
                  {formatDuration(seconds(step.started_at, run.steps[index + 1]?.started_at ?? run.finished_at))}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </details>
    </li>
  );
}
