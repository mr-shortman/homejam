/** Settings → Devices, only inside the desktop app: autostart and its version. */
import { useEffect, useState } from "react";
import { desktopShell } from "../desktop/shell";
import { defineMessages, useT } from "../i18n";
import { Button } from "../ui/Button";
import { SettingGroup, SettingRow, SwitchRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    title: "Desktop app",
    autostart: "Start when you log in",
    autostartHint: "The app starts in the tray, so that this computer can be chosen as a device.",
    version: "Version {version}",
    ready: "Version {version} is ready. It is there after the next start of the app.",
    restart: "Restart",
  },
  de: {
    title: "Desktop-App",
    autostart: "Beim Anmelden starten",
    autostartHint: "Die App startet im Tray, damit dieser Computer als Gerät wählbar ist.",
    version: "Version {version}",
    ready: "Version {version} ist bereit. Sie ist nach dem nächsten Start der App da.",
    restart: "Neu starten",
  },
});

export function DesktopSection() {
  const t = useT(messages);
  const shell = desktopShell();
  const [autostart, setAutostart] = useState<boolean | null>(null);
  const [version, setVersion] = useState<{ installed: string; ready: string | null } | null>(null);

  useEffect(() => {
    void shell?.getAutostart().then(setAutostart);
    void shell?.getVersion?.().then(setVersion);
  }, [shell]);

  if (!shell) return null;
  return (
    <SettingGroup title={t("title")}>
      <SwitchRow
        title={t("autostart")}
        hint={t("autostartHint")}
        checked={autostart === true}
        disabled={autostart === null}
        onChange={(checked) => void shell.setAutostart(checked).then(setAutostart)}
      />
      {version && (
        <SettingRow
          title={t("version", { version: version.installed })}
          hint={version.ready ? t("ready", { version: version.ready }) : undefined}
        >
          {version.ready && <Button onClick={() => shell.restart?.()}>{t("restart")}</Button>}
        </SettingRow>
      )}
    </SettingGroup>
  );
}
