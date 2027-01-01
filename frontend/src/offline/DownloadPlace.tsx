/** Where the downloads lie and in which format: a setting, and a bar when the browser wants to be asked for the folder again. */
import { useState } from "react";
import { FolderLock } from "lucide-react";
import { desktopShell } from "../desktop/shell";
import { defineMessages, useT } from "../i18n";
import { Button } from "../ui/Button";
import { chooseSongFormat, useSongFormat } from "./format";
import type { SongFormat } from "./names";
import { askForAccess, canChooseFolder, chooseBrowserStorage, chooseFolder } from "./places";
import { useOffline } from "./store";
import { placeChanged, syncOffline } from "./sync";

const messages = defineMessages({
  en: {
    title: "Storage location",
    browser: "In the browser",
    app: "In the app",
    choose: "Choose folder",
    change: "Change",
    useBrowser: "Use the browser",
    useApp: "Use the app",
    hint: "Your downloads move along when you change it. In a folder you choose they get readable names and tags, for example for DJ software: a folder for each playlist and album, with files like “Artist - Title”.",
    folderHint:
      "A folder for each playlist and album. A song in two playlists is there twice. Homejam deletes what you no longer download, so do not keep files of your own in here.",
    format: "File format",
    aac: "AAC (.m4a)",
    best: "Best quality (FLAC, otherwise AAC)",
    mp3: "MP3, 320 kbit/s",
    aacHint: "Small files without another conversion. Most players and DJ software read them.",
    bestHint: "Large files for songs the server has lossless. The player has to read FLAC.",
    mp3Hint: "Runs on nearly every device. The server converts every song, so it takes longer and loses a little quality.",
    unsupported:
      "This browser does not let web pages use a folder. Chrome and Edge on a computer can do it, and so can the apps of Homejam.",
    oldShell: "Update the desktop app to choose a folder.",
    gone: "The folder cannot be reached. Connect the drive or choose another place.",
    ask: "The browser needs your permission to use the folder again.",
    allow: "Allow access",
    failed: "This folder cannot be used. Choose another one.",
  },
  de: {
    title: "Speicherort",
    browser: "Im Browser",
    app: "In der App",
    choose: "Ordner wählen",
    change: "Ändern",
    useBrowser: "Browser verwenden",
    useApp: "App verwenden",
    hint: "Wenn du ihn änderst, ziehen deine Downloads mit um. In einem eigenen Ordner bekommen sie lesbare Namen und Tags, zum Beispiel für DJ-Software: ein Ordner pro Playlist und Album, darin Dateien wie „Künstler - Titel“.",
    folderHint:
      "Ein Ordner pro Playlist und Album. Ein Song in zwei Playlists liegt doppelt da. Homejam löscht, was du nicht mehr herunterlädst, also lege hier keine eigenen Dateien ab.",
    format: "Dateiformat",
    aac: "AAC (.m4a)",
    best: "Beste Qualität (FLAC, sonst AAC)",
    mp3: "MP3, 320 kbit/s",
    aacHint: "Kleine Dateien ohne erneutes Umwandeln. Die meisten Player und DJ-Programme lesen sie.",
    bestHint: "Große Dateien bei Songs, die der Server verlustfrei hat. Der Player muss FLAC lesen können.",
    mp3Hint: "Läuft auf fast jedem Gerät. Der Server wandelt jeden Song um, das dauert länger und kostet etwas Qualität.",
    unsupported:
      "Dieser Browser lässt Webseiten keinen Ordner verwenden. Chrome und Edge am Computer können das, ebenso die Apps von Homejam.",
    oldShell: "Aktualisiere die Desktop-App, um einen Ordner zu wählen.",
    gone: "Der Ordner ist nicht erreichbar. Schließe das Laufwerk an oder wähle einen anderen Ort.",
    ask: "Der Browser braucht deine Erlaubnis, um den Ordner wieder zu verwenden.",
    allow: "Zugriff erlauben",
    failed: "Dieser Ordner lässt sich nicht verwenden. Wähle einen anderen.",
  },
});

const FORMATS: SongFormat[] = ["aac", "best", "mp3"];

function FormatSetting() {
  const t = useT(messages);
  const format = useSongFormat((state) => state.format);
  return (
    <div className="space-y-1">
      <label htmlFor="settings-download-format" className="text-sm font-medium">
        {t("format")}
      </label>
      <select
        id="settings-download-format"
        className="field max-w-xs"
        aria-describedby="settings-download-format-hint"
        value={format}
        onChange={(event) => {
          chooseSongFormat(event.target.value as SongFormat);
          void syncOffline();
        }}
      >
        {FORMATS.map((name) => (
          <option key={name} value={name}>
            {t(name)}
          </option>
        ))}
      </select>
      <p id="settings-download-format-hint" className="text-sm text-text-muted">
        {t(`${format}Hint`)}
      </p>
    </div>
  );
}

async function allowAccess(): Promise<void> {
  await askForAccess();
  await placeChanged();
}

export function DownloadPlace() {
  const t = useT(messages);
  const folder = useOffline((state) => state.folder);
  const access = useOffline((state) => state.access);
  const [failed, setFailed] = useState(false);
  const inShell = desktopShell() !== undefined;
  const supported = canChooseFolder();

  async function change(choose: () => Promise<boolean | void>): Promise<void> {
    setFailed(false);
    try {
      if ((await choose()) !== false) void placeChanged();
    } catch {
      setFailed(true);
    }
  }

  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1 basis-40">
          <h3 className="text-sm font-medium">{t("title")}</h3>
          <p className="text-sm break-words text-text-muted">{folder ?? t(inShell ? "app" : "browser")}</p>
        </div>
        {supported && (
          <Button size="sm" onClick={() => void change(chooseFolder)}>
            {t(folder === null ? "choose" : "change")}
          </Button>
        )}
        {folder !== null && (
          <Button size="sm" onClick={() => void change(chooseBrowserStorage)}>
            {t(inShell ? "useApp" : "useBrowser")}
          </Button>
        )}
      </div>
      {access === "gone" && (
        <p className="text-sm text-danger" role="alert">
          {t("gone")}
        </p>
      )}
      {access === "ask" && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="min-w-0 flex-1 basis-40 text-sm">{t("ask")}</p>
          <Button size="sm" variant="primary" onClick={() => void allowAccess()}>
            {t("allow")}
          </Button>
        </div>
      )}
      {failed && (
        <p className="text-sm text-danger" role="alert">
          {t("failed")}
        </p>
      )}
      {folder !== null && <FormatSetting />}
      <p className="text-sm text-text-muted">
        {t(folder !== null ? "folderHint" : supported ? "hint" : inShell ? "oldShell" : "unsupported")}
      </p>
    </div>
  );
}

/** Without the permission nothing downloaded plays, so it is not hidden in the settings. */
export function FolderAccessBanner() {
  const t = useT(messages);
  const needed = useOffline((state) => state.access === "ask" && state.sources.length > 0);
  if (!needed) return null;
  return (
    <div
      role="status"
      className="mx-4 mb-2 flex min-h-11 shrink-0 items-center gap-3 rounded-2xl bg-surface-hover pl-4 text-sm md:mx-6"
    >
      <FolderLock size={18} className="shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1 py-2">{t("ask")}</span>
      <button
        type="button"
        className="min-h-11 shrink-0 rounded-2xl px-4 font-semibold text-accent hover:underline"
        onClick={() => void allowAccess()}
      >
        {t("allow")}
      </button>
    </div>
  );
}
