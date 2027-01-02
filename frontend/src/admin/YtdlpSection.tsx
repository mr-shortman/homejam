/** Admin yt-dlp group: how the downloads are, the version, the update button and the restart badge. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { AdminStats } from "../lib/types";
import { Button } from "../ui/Button";
import { Facts, SettingGroup, SettingRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    maxParallel: "Max parallel downloads",
    hint: "The part that reads YouTube. The server keeps it up to date by itself.",
    updateShort: "Update",
    lastCheck: "Last check",
    lastUpdate: "Last update",
    lastDownload: "Last successful download",
    never: "Never",
    update: "Update yt-dlp",
    managed: "Update yt-dlp when you update the server.",
    updated: "{old} → {new}",
    restartPending: "Restart pending",
    restartNote: "The server restarts when running downloads are finished.",
  },
  de: {
    maxParallel: "Maximale parallele Downloads",
    hint: "Der Teil, der YouTube liest. Der Server hält ihn selbst aktuell.",
    updateShort: "Aktualisieren",
    lastCheck: "Letzte Prüfung",
    lastUpdate: "Letztes Update",
    lastDownload: "Letzter erfolgreicher Download",
    never: "Nie",
    update: "yt-dlp aktualisieren",
    managed: "Aktualisiere yt-dlp zusammen mit dem Server.",
    updated: "{old} → {new}",
    restartPending: "Neustart ausstehend",
    restartNote: "Der Server startet neu, sobald laufende Downloads fertig sind.",
  },
});

interface YtdlpUpdateResult {
  old_version: string;
  new_version: string;
  restart_pending: boolean;
}

interface YtdlpSectionProps {
  stats: AdminStats;
}

export function YtdlpSection({ stats }: YtdlpSectionProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();

  const update = useMutation({
    mutationFn: () => api.post<YtdlpUpdateResult>("/api/admin/ytdlp/update"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
    },
  });

  const ytdlp = stats.ytdlp;
  const result = update.data;

  return (
    <SettingGroup>
      <Facts
        rows={[
          [t("lastDownload"), stats.last_download_success_at ? formatDateTime(stats.last_download_success_at, locale) : t("never")],
          [t("maxParallel"), stats.config.max_parallel_downloads],
        ]}
      />
      <SettingRow
        title={
          <span className="flex flex-wrap items-center gap-2">
            {`yt-dlp ${ytdlp.version}`}
            {ytdlp.restart_pending && (
              <span className="rounded-full bg-warning/20 px-2.5 py-0.5 text-xs font-medium text-warning">{t("restartPending")}</span>
            )}
          </span>
        }
        hint={t(ytdlp.updates_enabled ? "hint" : "managed")}
        error={update.isError ? errorMessage(update.error, locale) : null}
        below={
          <>
            {result !== undefined && (
              <div className="text-sm" role="status">
                <p className="font-medium">{t("updated", { old: result.old_version, new: result.new_version })}</p>
                {result.restart_pending && <p className="text-text-muted">{t("restartNote")}</p>}
              </div>
            )}
            {ytdlp.updates_enabled && (
              <Facts
                rows={[
                  [t("lastCheck"), ytdlp.last_check_at ? formatDateTime(ytdlp.last_check_at, locale) : t("never")],
                  [t("lastUpdate"), ytdlp.last_update_at ? formatDateTime(ytdlp.last_update_at, locale) : t("never")],
                ]}
              />
            )}
          </>
        }
      >
        {ytdlp.updates_enabled && (
          <Button disabled={update.isPending} aria-label={t("update")} onClick={() => update.mutate()}>
            {t("updateShort")}
          </Button>
        )}
      </SettingRow>
    </SettingGroup>
  );
}
