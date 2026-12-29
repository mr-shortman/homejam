/** Admin area: users, invites, storage, yt-dlp, cookies, all jobs, server config. */
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { JobList } from "../import/JobList";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { AdminStats } from "../lib/types";
import { AnalyzersSection } from "./AnalyzersSection";
import { CookiesSection } from "./CookiesSection";
import { InvitesSection } from "./InvitesSection";
import { MusicFoldersSection } from "./MusicFoldersSection";
import { NodesSection } from "./nodes/NodesSection";
import { StorageSection } from "./StorageSection";
import { TransferSection } from "./TransferSection";
import { UsersSection } from "./UsersSection";
import { YtdlpSection } from "./YtdlpSection";
import { SettingsLayout } from "../settings/SettingsLayout";
import { Spinner } from "../ui/Spinner";

const messages = defineMessages({
  en: {
    jobs: "All imports",
    server: "Server",
    maxParallel: "Max parallel downloads",
    publicUrl: "Public URL",
    lastBackup: "Last backup",
  },
  de: {
    jobs: "Alle Importe",
    server: "Server",
    maxParallel: "Maximale parallele Downloads",
    publicUrl: "Öffentliche URL",
    lastBackup: "Letztes Backup",
  },
});

/** How soon to ask again while the server measures its folders. */
const REFRESH_MS = 2000;

export function AdminPage() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const stats = useQuery({
    queryKey: ["admin", "stats"],
    queryFn: () => api.get<AdminStats>("/api/admin/stats"),
    refetchInterval: (query) => (query.state.data?.storage.measuring ? REFRESH_MS : false),
  });

  /** Only the sections with numbers wait for them; an error is shown once, above all sections. */
  const withStats = (render: (data: AdminStats) => ReactNode) => {
    if (stats.data) return render(stats.data);
    return stats.isPending ? <Spinner /> : null;
  };

  return (
    <SettingsLayout active="admin">
      {stats.isError && !stats.data && (
        <p className="text-sm text-danger">{errorMessage(stats.error, locale)}</p>
      )}
      <UsersSection />
      <InvitesSection />
      {withStats((data) => (
        <StorageSection storage={data.storage} tracks={data.tracks} />
      ))}
      <NodesSection />
      <MusicFoldersSection />
      <TransferSection />
      <AnalyzersSection />
      {withStats((data) => (
        <YtdlpSection stats={data} />
      ))}
      {withStats((data) => (
        <CookiesSection cookies={data.cookies} />
      ))}
      <section className="space-y-3">
        <h2>{t("jobs")}</h2>
        <JobList scope="all" />
      </section>
      <section className="space-y-3">
        <h2>{t("server")}</h2>
        {withStats((data) => (
          <dl className="card grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2 text-sm">
            <div className="flex justify-between gap-2">
              <dt className="text-text-muted">{t("maxParallel")}</dt>
              <dd className="font-medium">{data.config.max_parallel_downloads}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-text-muted">{t("publicUrl")}</dt>
              <dd className="truncate font-medium">{data.config.public_url}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-text-muted">{t("lastBackup")}</dt>
              <dd className="font-medium">
                {data.last_backup_at ? formatDateTime(data.last_backup_at, locale) : "–"}
              </dd>
            </div>
          </dl>
        ))}
      </section>
    </SettingsLayout>
  );
}
