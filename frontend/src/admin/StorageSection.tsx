/** Admin storage overview: audio, covers, database, backups, disk usage and track counts. */
import { defineMessages, useT } from "../i18n";
import { formatBytes } from "../lib/format";
import type { AdminStats } from "../lib/types";

const messages = defineMessages({
  en: {
    heading: "Storage",
    audio: "Audio",
    covers: "Covers",
    database: "Database",
    backups: "Backups",
    diskFree: "{free} free of {total}",
    measuring: "Calculating…",
    musicDisk: "Music: {free} free of {total}",
    databaseDisk: "Database and covers: {free} free of {total}",
    tracksHeading: "Tracks",
    total: "Total",
    ready: "Ready",
    failed: "Failed",
    pending: "Pending",
  },
  de: {
    heading: "Speicher",
    audio: "Audio",
    covers: "Cover",
    database: "Datenbank",
    backups: "Backups",
    diskFree: "{free} frei von {total}",
    measuring: "Wird berechnet…",
    musicDisk: "Musik: {free} frei von {total}",
    databaseDisk: "Datenbank und Cover: {free} frei von {total}",
    tracksHeading: "Titel",
    total: "Gesamt",
    ready: "Bereit",
    failed: "Fehlgeschlagen",
    pending: "Ausstehend",
  },
});

interface StorageSectionProps {
  storage: AdminStats["storage"];
  tracks: AdminStats["tracks"];
}

export function StorageSection({ storage, tracks }: StorageSectionProps) {
  const t = useT(messages);
  const disk = { free: formatBytes(storage.disk_free_bytes), total: formatBytes(storage.disk_total_bytes) };
  const { media_disk_free_bytes: mediaFree, media_disk_total_bytes: mediaTotal } = storage;

  const folderSize = (bytes: number | null) => {
    if (bytes !== null) return formatBytes(bytes);
    return storage.measuring ? t("measuring") : "–";
  };

  const rows: Array<[string, string]> = [
    [t("audio"), folderSize(storage.audio_bytes)],
    [t("covers"), folderSize(storage.covers_bytes)],
    [t("database"), formatBytes(storage.db_bytes)],
    [t("backups"), folderSize(storage.backups_bytes)],
  ];

  return (
    <section className="space-y-3">
      <h2>{t("heading")}</h2>
      <dl className="card grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-text-muted">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      {mediaFree !== null && mediaTotal !== null ? (
        <>
          <DiskBar
            free={mediaFree}
            total={mediaTotal}
            label={t("musicDisk", { free: formatBytes(mediaFree), total: formatBytes(mediaTotal) })}
          />
          <DiskBar
            free={storage.disk_free_bytes}
            total={storage.disk_total_bytes}
            label={t("databaseDisk", disk)}
          />
        </>
      ) : (
        <DiskBar
          free={storage.disk_free_bytes}
          total={storage.disk_total_bytes}
          label={t("diskFree", disk)}
        />
      )}
      <div>
        <h3 className="text-sm font-semibold">{t("tracksHeading")}</h3>
        <dl className="mt-1 flex flex-wrap gap-x-6 gap-y-1 text-sm">
          <div className="flex gap-2">
            <dt className="text-text-muted">{t("total")}</dt>
            <dd className="font-medium">{tracks.total}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-text-muted">{t("ready")}</dt>
            <dd className="font-medium">{tracks.ready}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-text-muted">{t("failed")}</dt>
            <dd className="font-medium">{tracks.failed}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-text-muted">{t("pending")}</dt>
            <dd className="font-medium">{tracks.pending}</dd>
          </div>
        </dl>
      </div>
    </section>
  );
}

function DiskBar({ free, total, label }: { free: number; total: number; label: string }) {
  const usedPercent = total > 0 ? Math.min(100, (Math.max(0, total - free) / total) * 100) : 0;
  return (
    <div>
      <div
        className="h-2 w-full overflow-hidden rounded-full bg-surface-hover"
        role="progressbar"
        aria-label={label}
        aria-valuenow={Math.round(usedPercent)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full bg-accent" style={{ width: `${usedPercent}%` }} />
      </div>
      <p className="mt-1 text-sm text-text-muted">{label}</p>
    </div>
  );
}
