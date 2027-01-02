/** Settings page: one section per address, `/settings/:section`. */
import { LogOut } from "lucide-react";
import { useParams } from "react-router";
import { useLogout } from "../auth/useLogout";
import { useMe } from "../auth/useMe";
import { desktopShell } from "../desktop/shell";
import { ExchangeSection } from "../exchange/ExchangeSection";
import { defineMessages, useT } from "../i18n";
import { useConnection } from "../lib/connection";
import type { Me } from "../lib/types";
import { DownloadsSection } from "../offline/DownloadsSection";
import { OfflineModeSetting } from "../offline/OfflineModeSetting";
import { Button } from "../ui/Button";
import { SettingGroup } from "../ui/Setting";
import { AnalyzePrivateSetting } from "./AnalyzePrivateSetting";
import { AppearanceSection } from "./AppearanceSection";
import { AppSection } from "./AppSection";
import { CrossfadeSetting } from "./CrossfadeSetting";
import { DesktopSection } from "./DesktopSection";
import { DevicesSection } from "./DevicesSection";
import { HeardElsewhereSetting } from "./HeardElsewhereSetting";
import { NormalizeSetting } from "./NormalizeSetting";
import { PasswordSetting } from "./PasswordSetting";
import { PrivateImportSetting } from "./PrivateImportSetting";
import { RadioHistorySetting } from "./RadioHistorySetting";
import { RadioListSetting } from "./RadioListSetting";
import { ServerSection } from "./ServerSection";
import { SessionsSection } from "./SessionsSection";
import { SETTINGS_SECTIONS, SettingsLayout, type SettingsSection } from "./SettingsLayout";
import { ShortcutSection } from "./ShortcutSection";
import { SmartShuffleSetting } from "./SmartShuffleSetting";
import { SongSourceSetting } from "./SongSourceSetting";

const messages = defineMessages({
  en: { logout: "Log out", songs: "Private songs", remembered: "What the server remembers" },
  de: { logout: "Abmelden", songs: "Private Songs", remembered: "Was sich der Server merkt" },
});

function isSection(value: string | undefined): value is SettingsSection {
  return SETTINGS_SECTIONS.some((section) => section === value);
}

export function SettingsPage() {
  const user = useMe().data;
  const { section } = useParams<{ section?: string }>();
  if (!user) return null;
  // With room the list stands beside the first section, without it alone.
  const index = !isSection(section);
  const active = index ? "appearance" : section;
  return (
    <SettingsLayout active={active} index={index}>
      <Section section={active} user={user} />
    </SettingsLayout>
  );
}

function Section({ section, user }: { section: SettingsSection; user: Me }) {
  const t = useT(messages);
  switch (section) {
    case "appearance":
      return <AppearanceSection user={user} />;
    case "playback":
      return (
        <SettingGroup>
          <NormalizeSetting user={user} />
          <CrossfadeSetting user={user} />
          <SmartShuffleSetting user={user} />
          <RadioListSetting user={user} />
          <SongSourceSetting />
        </SettingGroup>
      );
    case "devices":
      return (
        <>
          <DevicesSection />
          <DesktopSection />
        </>
      );
    case "offline":
      return (
        <>
          <OfflineModeSetting />
          <DownloadsSection />
          {!desktopShell() && <AppSection />}
        </>
      );
    case "exchange":
      return (
        <>
          <ExchangeSection />
          <ShortcutSection />
        </>
      );
    case "privacy":
      return (
        <>
          <SettingGroup title={t("songs")}>
            <PrivateImportSetting user={user} />
            <AnalyzePrivateSetting user={user} />
          </SettingGroup>
          <SettingGroup title={t("remembered")}>
            <RadioHistorySetting />
            <HeardElsewhereSetting />
          </SettingGroup>
        </>
      );
    case "account":
      return (
        <>
          <SettingGroup>
            <AccountRow user={user} />
            <PasswordSetting />
            <ServerSection />
          </SettingGroup>
          <SessionsSection />
        </>
      );
  }
}

function AccountRow({ user }: { user: Me }) {
  const t = useT(messages);
  const { logout, pending } = useLogout();
  const offlineMode = useConnection((state) => state.offlineMode);
  return (
    <div className="flex items-center gap-4">
      <span
        aria-hidden="true"
        className="hero flex size-12 shrink-0 items-center justify-center rounded-full text-lg font-semibold uppercase"
      >
        {user.username.slice(0, 1)}
      </span>
      <span className="min-w-0 flex-1 truncate text-lg font-semibold">{user.username}</span>
      <Button disabled={pending || offlineMode} onClick={() => void logout()}>
        <LogOut size={18} aria-hidden="true" />
        {t("logout")}
      </Button>
    </div>
  );
}
