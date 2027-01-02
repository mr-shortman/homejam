/** Settings → Account: where this account is logged in. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatRelative } from "../lib/format";
import type { SessionInfo } from "../lib/types";
import { Button } from "../ui/Button";
import { SettingGroup } from "../ui/Setting";
import { appDeviceName, describeUserAgent } from "./userAgent";

const messages = defineMessages({
  en: {
    sessions: "Active sessions",
    thisDevice: "This device",
    signOut: "Sign out",
    unknownDevice: "Unknown device",
    deviceLine: "{browser} on {os}",
    lastSeen: "Last seen {when}",
  },
  de: {
    sessions: "Aktive Sitzungen",
    thisDevice: "Dieses Gerät",
    signOut: "Abmelden",
    unknownDevice: "Unbekanntes Gerät",
    deviceLine: "{browser} auf {os}",
    lastSeen: "Zuletzt aktiv {when}",
  },
});

export function SessionsSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api.get<SessionInfo[]>("/api/me/sessions"),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.delete<void>(`/api/me/sessions/${id}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  });
  const error = revoke.error ?? sessions.error;

  return (
    <SettingGroup title={t("sessions")}>
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      {(sessions.data ?? []).map((session) => {
        const device = describeUserAgent(session.user_agent);
        return (
          <div key={session.id} className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-2 text-sm font-medium">
                <span>
                  {device
                    ? t("deviceLine", { browser: device.browser, os: device.os })
                    : (appDeviceName(session.user_agent) ?? t("unknownDevice"))}
                </span>
                {session.current && (
                  <span className="rounded-full bg-accent/20 px-2.5 py-0.5 text-xs text-accent">{t("thisDevice")}</span>
                )}
              </div>
              <div className="text-sm text-text-muted">
                {t("lastSeen", { when: formatRelative(session.last_seen_at, locale) })}
              </div>
            </div>
            {!session.current && (
              <Button size="sm" disabled={revoke.isPending} onClick={() => revoke.mutate(session.id)}>
                {t("signOut")}
              </Button>
            )}
          </div>
        );
      })}
    </SettingGroup>
  );
}
