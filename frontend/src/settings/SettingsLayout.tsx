/** Head of the settings: title and one tab per section. The admin area is a tab as well. */
import type { ReactNode } from "react";
import { Link } from "react-router";
import { useTroubledNodes } from "../admin/nodes/useNodes";
import { useMe } from "../auth/useMe";
import { defineMessages, useT } from "../i18n";
import { chipRowClass } from "../ui/Chips";

const messages = defineMessages({
  en: {
    title: "Settings",
    appearance: "Appearance",
    playback: "Playback",
    devices: "Devices",
    offline: "Offline",
    exchange: "Import and export",
    account: "Account",
    admin: "Admin",
    attention: "needs your attention",
  },
  de: {
    title: "Einstellungen",
    appearance: "Darstellung",
    playback: "Wiedergabe",
    devices: "Geräte",
    offline: "Offline",
    exchange: "Import und Export",
    account: "Konto",
    admin: "Verwaltung",
    attention: "braucht dich",
  },
});

export const SETTINGS_SECTIONS = ["appearance", "playback", "devices", "offline", "exchange", "account"] as const;
export type SettingsSection = (typeof SETTINGS_SECTIONS)[number];

interface SettingsLayoutProps {
  active: SettingsSection | "admin";
  children: ReactNode;
}

export function SettingsLayout({ active, children }: SettingsLayoutProps) {
  const t = useT(messages);
  const isAdmin = useMe().data?.role === "admin";
  const attention = useTroubledNodes().length > 0;
  return (
    <div className="page">
      <h1>{t("title")}</h1>
      <nav className={chipRowClass} aria-label={t("title")}>
        {SETTINGS_SECTIONS.map((section) => (
          <Link
            key={section}
            to={`/settings/${section}`}
            className="chip"
            aria-current={active === section ? "page" : undefined}
          >
            {t(section)}
          </Link>
        ))}
        {isAdmin && (
          <Link to="/admin" className="chip" aria-current={active === "admin" ? "page" : undefined}>
            {t("admin")}
            {attention && <span role="img" aria-label={t("attention")} className="size-2.5 rounded-full bg-danger" />}
          </Link>
        )}
      </nav>
      <div className="max-w-3xl space-y-9">{children}</div>
    </div>
  );
}
