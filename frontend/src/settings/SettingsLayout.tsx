/**
 * Frame of the settings and of the admin area. With room a list of all pages stands beside the open one. Without, `/settings`
 * is that list alone, and every page leads back to it. How much room there is depends on the page, not on the window: the
 * queue may be open next to it.
 */
import { useId, type ReactNode } from "react";
import {
  ArrowDownToLine,
  AudioLines,
  ChevronLeft,
  ChevronRight,
  CircleUserRound,
  FolderOpen,
  HardDriveDownload,
  LayoutDashboard,
  Lock,
  MonitorSpeaker,
  Palette,
  Play,
  Replace,
  Server,
  ServerCog,
  Users,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router";
import { useTroubledNodes } from "../admin/nodes/useNodes";
import { useMe } from "../auth/useMe";
import { defineMessages, useT } from "../i18n";

const messages = defineMessages({
  en: {
    title: "Settings",
    appearance: "Appearance",
    appearanceHint: "Brightness, color, language",
    playback: "Playback",
    playbackHint: "Volume, crossfade, radios",
    devices: "Devices",
    devicesHint: "Your devices, speakers, bridges",
    offline: "Offline",
    offlineHint: "Downloads, storage location, apps",
    exchange: "Import and export",
    exchangeHint: "Take your music along, share from the iPhone",
    privacy: "Privacy",
    privacyHint: "Private songs, what the radio remembers",
    account: "Account",
    accountHint: "Password, logins, server",
    admin: "Admin",
    adminHint: "Users, music, downloads, backups",
    overview: "Overview",
    users: "Users and invites",
    music: "Music",
    downloads: "Downloads",
    nodes: "Nodes and backups",
    analysis: "Sound analysis",
    attention: "needs your attention",
  },
  de: {
    title: "Einstellungen",
    appearance: "Darstellung",
    appearanceHint: "Helligkeit, Farbe, Sprache",
    playback: "Wiedergabe",
    playbackHint: "Lautstärke, Überblenden, Radios",
    devices: "Geräte",
    devicesHint: "Deine Geräte, Lautsprecher, Bridges",
    offline: "Offline",
    offlineHint: "Downloads, Speicherort, Apps",
    exchange: "Import und Export",
    exchangeHint: "Musik mitnehmen, Teilen vom iPhone",
    privacy: "Privatsphäre",
    privacyHint: "Private Songs, Gedächtnis des Radios",
    account: "Konto",
    accountHint: "Passwort, Anmeldungen, Server",
    admin: "Verwaltung",
    adminHint: "Nutzer, Musik, Downloads, Backups",
    overview: "Übersicht",
    users: "Nutzer und Einladungen",
    music: "Musik",
    downloads: "Downloads",
    nodes: "Nodes und Backups",
    analysis: "Klanganalyse",
    attention: "braucht dich",
  },
});

export const SETTINGS_SECTIONS = [
  "appearance",
  "playback",
  "devices",
  "offline",
  "exchange",
  "privacy",
  "account",
] as const;
export type SettingsSection = (typeof SETTINGS_SECTIONS)[number];

export const ADMIN_SECTIONS = ["overview", "users", "music", "downloads", "nodes", "analysis"] as const;
export type AdminSection = (typeof ADMIN_SECTIONS)[number];

export const SECTION_ICONS: Record<SettingsSection | AdminSection, LucideIcon> = {
  appearance: Palette,
  playback: Play,
  devices: MonitorSpeaker,
  offline: ArrowDownToLine,
  exchange: Replace,
  privacy: Lock,
  account: CircleUserRound,
  overview: LayoutDashboard,
  users: Users,
  music: FolderOpen,
  downloads: HardDriveDownload,
  nodes: Server,
  analysis: AudioLines,
};

export function adminPath(section: AdminSection): string {
  return section === "overview" ? "/admin" : `/admin/${section}`;
}

function isAdminSection(section: SettingsSection | AdminSection): section is AdminSection {
  return ADMIN_SECTIONS.some((value) => value === section);
}

interface SettingsLayoutProps {
  active: SettingsSection | AdminSection;
  /** The address names no page: without room for both only the list is shown. */
  index?: boolean;
  children: ReactNode;
}

export function SettingsLayout({ active, index = false, children }: SettingsLayoutProps) {
  const t = useT(messages);
  const isAdmin = useMe().data?.role === "admin";
  const attention = useTroubledNodes().length > 0;
  const dot = attention && <span role="img" aria-label={t("attention")} className="size-2.5 shrink-0 rounded-full bg-danger" />;
  const inAdmin = isAdminSection(active);
  const parent = inAdmin && active !== "overview" ? { to: "/admin", label: t("admin") } : { to: "/settings", label: t("title") };
  const ListTitle = index ? "h1" : "h2";
  const PageTitle = index ? "h2" : "h1";

  return (
    <div className="page @container">
      <div className="@2xl:grid @2xl:grid-cols-[13rem_minmax(0,1fr)] @2xl:gap-x-8 @4xl:grid-cols-[14.5rem_minmax(0,1fr)] @4xl:gap-x-12">
        <nav aria-label={t("title")} className={`space-y-4 @2xl:sticky @2xl:top-1 @2xl:max-h-[calc(100dvh-14rem)] @2xl:space-y-2.5 @2xl:self-start @2xl:overflow-y-auto ${index ? "" : "hidden @2xl:block"}`}>
          <ListTitle className="text-3xl @2xl:px-3 @2xl:text-xl">{t("title")}</ListTitle>
          <ul className="space-y-1 @2xl:space-y-0.5 @max-2xl:rounded-2xl @max-2xl:bg-surface-raised @max-2xl:p-1.5">
            {SETTINGS_SECTIONS.map((section) => (
              <NavRow
                key={section}
                to={`/settings/${section}`}
                icon={SECTION_ICONS[section]}
                label={t(section)}
                hint={t(`${section}Hint`)}
                active={active === section}
              />
            ))}
          </ul>
          {isAdmin && (
            <>
              <ul className="rounded-2xl bg-surface-raised p-1.5 @2xl:hidden">
                <NavRow to="/admin" icon={ServerCog} label={t("admin")} hint={t("adminHint")} active={false} mark={dot} />
              </ul>
              <div className="space-y-0.5 @max-2xl:hidden">
                <p className="px-3 pt-1 pb-1 text-sm text-text-muted">{t("admin")}</p>
                <ul className="space-y-0.5">
                  {ADMIN_SECTIONS.map((section) => (
                    <NavRow
                      key={section}
                      to={adminPath(section)}
                      icon={SECTION_ICONS[section]}
                      label={t(section)}
                      active={active === section}
                      mark={section === "nodes" && dot}
                    />
                  ))}
                </ul>
              </div>
            </>
          )}
        </nav>
        <div className={`min-w-0 max-w-3xl space-y-6 ${index ? "hidden @2xl:block" : ""}`}>
          <div className="space-y-1">
            <Link
              to={parent.to}
              className="-ml-1.5 inline-flex min-h-9 items-center gap-0.5 pr-2 text-sm font-medium text-text-muted hover:text-text pointer-coarse:min-h-11 @2xl:hidden"
            >
              <ChevronLeft size={18} aria-hidden="true" />
              {parent.label}
            </Link>
            <PageTitle className="text-3xl md:text-3xl">{t(active === "overview" ? "admin" : active)}</PageTitle>
          </div>
          <div className="space-y-9">{children}</div>
        </div>
      </div>
    </div>
  );
}

interface NavRowProps {
  to: string;
  icon: LucideIcon;
  label: string;
  /** Only where the list has the page for itself. */
  hint?: string;
  active: boolean;
  mark?: ReactNode;
}

function NavRow({ to, icon: Icon, label, hint, active, mark }: NavRowProps) {
  const id = useId();
  return (
    <li>
      <Link
        to={to}
        aria-labelledby={`${id}-label`}
        aria-describedby={hint === undefined ? undefined : `${id}-hint`}
        aria-current={active ? "page" : undefined}
        className="flex min-h-15 items-center gap-3 rounded-xl px-2.5 py-2 hover:bg-surface-hover @2xl:min-h-9 @2xl:rounded-full @2xl:px-3 @2xl:py-1 @2xl:text-text-muted @2xl:hover:bg-surface-raised @2xl:hover:text-text @2xl:aria-[current=page]:bg-surface-raised @2xl:aria-[current=page]:text-text @2xl:pointer-coarse:min-h-11"
      >
        <span className="flex shrink-0 items-center justify-center text-accent @max-2xl:size-10 @max-2xl:rounded-xl @max-2xl:bg-surface-hover @2xl:text-current">
          <Icon size={19} aria-hidden="true" />
        </span>
        <span className="min-w-0 flex-1">
          <span id={`${id}-label`} className="flex items-center gap-2 font-semibold @2xl:text-sm @2xl:font-medium">
            <span className="truncate">{label}</span>
            {mark && <> {mark}</>}
          </span>
          {hint !== undefined && (
            <span id={`${id}-hint`} className="block truncate text-sm text-text-muted @2xl:hidden">
              {hint}
            </span>
          )}
        </span>
        <ChevronRight size={18} aria-hidden="true" className="shrink-0 text-text-muted @2xl:hidden" />
      </Link>
    </li>
  );
}
