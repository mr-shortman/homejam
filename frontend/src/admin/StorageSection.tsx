/** Admin storage overview: audio, covers, database, backups, disk usage and track counts. */
import { defineMessages, useLocale, useT } from "../i18n";
import { formatBytes } from "../lib/format";
import type { AdminStats } from "../lib/types";
import { Facts, GroupHead } from "../ui/Setting";

const messages = defineMessages({
  en: {
    heading: "Storage",
    used: "What needs how much",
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
    used: "Was wie viel braucht",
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
  const locale = useLocale((state) => state.locale);
  const count = (value: number) => value.toLocaleString(locale);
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
      <GroupHead title={t("heading")} />
      <div className="card rows">
        {mediaFree !== null && mediaTotal !== null ? (
          <>
            <DiskBar
              free={mediaFree}
              total={mediaTotal}
              label={t("musicDisk", { free: formatBytes(mediaFree), total: formatBytes(mediaTotal) })}
            />
            <DiskBar free={storage.disk_free_bytes} total={storage.disk_total_bytes} label={t("databaseDisk", disk)} />
          </>
        ) : (
          <DiskBar free={storage.disk_free_bytes} total={storage.disk_total_bytes} label={t("diskFree", disk)} />
        )}
        <div className="grid gap-x-10 gap-y-5 @xl:grid-cols-2">
          <div>
            <h3 className="mb-2 text-sm font-semibold">{t("used")}</h3>
            <Facts rows={rows} />
          </div>
          <div>
            <h3 className="mb-2 text-sm font-semibold">{t("tracksHeading")}</h3>
            <Facts
              rows={[
                [t("total"), count(tracks.total)],
                [t("ready"), count(tracks.ready)],
                [t("failed"), count(tracks.failed)],
                [t("pending"), count(tracks.pending)],
              ]}
            />
          </div>
        </div>
      </div>
    </section>
  );
}

function DiskBar({ free, total, label }: { free: number; total: number; label: string }) {
  const usedPercent = total > 0 ? Math.min(100, (Math.max(0, total - free) / total) * 100) : 0;
  return (
    <div>
      <p className="mb-2 text-sm font-medium">{label}</p>
      <div
        className="h-2 w-full overflow-hidden rounded-full bg-surface-hover"
        role="progressbar"
        aria-label={label}
        aria-valuenow={Math.round(usedPercent)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full bg-accent" style={{ width: `${usedPercent}%` }} />
      </div>
    </div>
  );
}
