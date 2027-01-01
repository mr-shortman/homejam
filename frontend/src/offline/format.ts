/** The format of the downloads in a folder, a choice of this device. In the storage of the browser they are always AAC. */
import { create } from "zustand";
import { defineMessages, translator, useLocale } from "../i18n";
import type { FolderNames, SongFormat } from "./names";

const STORAGE_KEY = "bs.downloadFormat";

function load(): SongFormat {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === "best" || stored === "mp3" ? stored : "aac";
  } catch {
    return "aac";
  }
}

export const useSongFormat = create<{ format: SongFormat }>(() => ({ format: load() }));

/** The next sync loads the files again. */
export function chooseSongFormat(format: SongFormat): void {
  try {
    localStorage.setItem(STORAGE_KEY, format);
  } catch {
    // storage unavailable: keep in memory only
  }
  useSongFormat.setState({ format });
}

const messages = defineMessages({
  en: { liked: "Liked songs", singles: "Single tracks" },
  de: { liked: "Lieblingssongs", singles: "Einzelne Titel" },
});

export function folderNames(): FolderNames {
  const t = translator(messages, useLocale.getState().locale);
  return { liked: t("liked"), singles: t("singles") };
}
