/** Admin area → music folders: collections on the server whose songs are played where they lie. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Trash2 } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatRelative } from "../lib/format";
import { useNodes } from "./nodes/useNodes";
import type { AdminUser, MusicFolder } from "../lib/types";
import { Button, IconButton } from "../ui/Button";
import { ConfirmDialog } from "../ui/Dialog";
import { MusicCopiesSetting } from "./MusicCopiesSetting";

const messages = defineMessages({
  en: {
    heading: "Music folders",
    intro: "Songs from these folders are in the library without being copied. Homejam only reads the folders and never changes a file.",
    none: "No folder is connected yet. Run ./setup.sh server on the server and add one under “More settings”.",
    visibleFor: "Who sees the songs of {name}",
    everybody: "Everybody",
    only: "Only {name}",
    use: "Use folder",
    scan: "Look for changes now",
    songs: "{count} songs",
    backup: "Also back up its files to the nodes",
    scanning: "Reading…",
    lastScan: "last read {when}",
    unreadable: "{count} files without readable audio",
    missing: "{count} songs without their file. They only play if an AAC file is left of them.",
    removeMissing: "Remove these songs",
    remove: "Stop using {name}",
    removeTitle: "Stop using this folder?",
    removeMessage: "Its songs disappear from the library, from all playlists and likes. The files in the folder stay.",
    removeConfirm: "Stop using",
    missingTitle: "Remove songs without a file?",
    missingMessage: "They also disappear from all playlists and likes.",
    missingConfirm: "Remove",
    unreadableFolder: "The server cannot read this folder. Does it exist, and may others read it?",
    not_found: "The server cannot read this folder at the moment. Its songs only play if there is an AAC file of them.",
    empty: "The folder is empty. Is the drive connected? Nothing is changed until the files are back.",
    overlap: "This folder contains the data of Homejam, or lies inside of it. Choose another one.",
    removed: "This folder is no longer in the settings of the server.",
  },
  de: {
    heading: "Musikordner",
    intro: "Songs aus diesen Ordnern stehen in der Bibliothek, ohne kopiert zu werden. Homejam liest die Ordner nur und ändert nie eine Datei.",
    none: "Noch ist kein Ordner verbunden. Starte auf dem Server ./setup.sh server und füge unter „Weitere Einstellungen“ einen hinzu.",
    visibleFor: "Wer die Songs aus {name} sieht",
    everybody: "Alle",
    only: "Nur {name}",
    use: "Ordner benutzen",
    scan: "Jetzt nach Änderungen suchen",
    songs: "{count} Songs",
    backup: "Dateien auch auf den Nodes sichern",
    scanning: "Wird gelesen…",
    lastScan: "zuletzt gelesen {when}",
    unreadable: "{count} Dateien ohne lesbaren Ton",
    missing: "{count} Songs ohne ihre Datei. Sie spielen nur, wenn es noch eine AAC-Datei von ihnen gibt.",
    removeMissing: "Diese Songs entfernen",
    remove: "{name} nicht mehr benutzen",
    removeTitle: "Diesen Ordner nicht mehr benutzen?",
    removeMessage: "Seine Songs verschwinden aus der Bibliothek, aus allen Playlists und Likes. Die Dateien im Ordner bleiben.",
    removeConfirm: "Nicht mehr benutzen",
    missingTitle: "Songs ohne Datei entfernen?",
    missingMessage: "Sie verschwinden auch aus allen Playlists und Likes.",
    missingConfirm: "Entfernen",
    unreadableFolder: "Der Server kann diesen Ordner nicht lesen. Gibt es ihn, und dürfen andere ihn lesen?",
    not_found: "Der Server kann diesen Ordner gerade nicht lesen. Seine Songs spielen nur, wenn es eine AAC-Datei von ihnen gibt.",
    empty: "Der Ordner ist leer. Ist das Laufwerk verbunden? Bis die Dateien wieder da sind, ändert sich nichts.",
    overlap: "Dieser Ordner enthält die Daten von Homejam oder liegt darin. Nimm einen anderen.",
    removed: "Dieser Ordner steht nicht mehr in den Einstellungen des Servers.",
  },
});

const URL = "/api/admin/music-folders";
const KEY = ["music-folders"];
/** The number of songs grows while a folder is read; only its beginning and end are sent as events. */
const REFRESH_MS = 5000;

type Question = { folder: MusicFolder; about: "folder" | "missing" };

export function MusicFoldersSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState<Question | null>(null);
  const folders = useQuery({
    queryKey: KEY,
    queryFn: () => api.get<MusicFolder[]>(URL),
    refetchInterval: (query) => (query.state.data?.some((folder) => folder.scanning) ? REFRESH_MS : false),
  });
  const users = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => api.get<AdminUser[]>("/api/users"),
  });
  const change = useMutation({
    mutationFn: (request: () => Promise<MusicFolder[] | void>) => request(),
    onSuccess: (list) => {
      if (list) queryClient.setQueryData(KEY, list);
    },
  });
  const error = change.error ?? folders.error;
  const list = folders.data ?? [];
  const inUse = list.some((folder) => folder.id !== null);

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2>{t("heading")}</h2>
        {inUse && (
          <IconButton
            label={t("scan")}
            size="sm"
            disabled={change.isPending || list.some((folder) => folder.scanning)}
            onClick={() => change.mutate(() => api.post<void>(`${URL}/scan`))}
          >
            <RefreshCw size={16} aria-hidden="true" />
          </IconButton>
        )}
      </div>
      <p className="text-sm text-text-muted">{t("intro")}</p>
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
      {folders.data?.length === 0 && <p className="text-sm">{t("none")}</p>}
      <ul className="space-y-2">
        {list.map((folder) => (
          <FolderRow
            key={folder.name}
            folder={folder}
            users={users.data ?? []}
            busy={change.isPending}
            onUse={(owner) =>
              change.mutate(() => api.post<MusicFolder[]>(URL, { name: folder.name, private_to: owner }))
            }
            onChange={(owner) =>
              change.mutate(() => api.patch<MusicFolder[]>(`${URL}/${folder.id}`, { private_to: owner }))
            }
            onBackUp={(backup) =>
              change.mutate(() => api.put<MusicFolder[]>(`${URL}/${folder.id}/backup`, { backup }))
            }
            onAsk={(about) => setQuestion({ folder, about })}
          />
        ))}
      </ul>
      {inUse && <MusicCopiesSetting />}
      <ConfirmDialog
        open={question !== null}
        title={t(question?.about === "missing" ? "missingTitle" : "removeTitle")}
        message={t(question?.about === "missing" ? "missingMessage" : "removeMessage")}
        confirmLabel={t(question?.about === "missing" ? "missingConfirm" : "removeConfirm")}
        danger
        onConfirm={() => {
          if (question === null) return;
          const path = `${URL}/${question.folder.id}${question.about === "missing" ? "/missing" : ""}`;
          change.mutate(() => api.delete<MusicFolder[]>(path));
        }}
        onClose={() => setQuestion(null)}
      />
    </section>
  );
}

interface FolderRowProps {
  folder: MusicFolder;
  users: AdminUser[];
  busy: boolean;
  onUse: (owner: number | null) => void;
  onChange: (owner: number | null) => void;
  onBackUp: (backup: boolean) => void;
  onAsk: (about: Question["about"]) => void;
}

function FolderRow({ folder, users, busy, onUse, onChange, onBackUp, onAsk }: FolderRowProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const [chosen, setChosen] = useState<number | null>(null);
  const isNew = folder.id === null;
  const hasNodes = (useNodes().data?.nodes.length ?? 0) > 0;
  const owner = isNew ? chosen : (folder.private_to?.id ?? null);
  const count = (value: number) => value.toLocaleString(locale);
  const facts = [
    t("songs", { count: count(folder.songs) }),
    folder.scanning
      ? t("scanning")
      : folder.last_scan_at !== null && t("lastScan", { when: formatRelative(folder.last_scan_at, locale) }),
    folder.unreadable > 0 && t("unreadable", { count: count(folder.unreadable) }),
  ].filter(Boolean);

  return (
    <li className="space-y-2 rounded-2xl bg-surface-raised px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1 basis-48">
          <div className="text-sm font-medium break-all">{folder.name}</div>
          {!isNew && <div className="text-xs text-text-muted tabular-nums">{facts.join(" · ")}</div>}
        </div>
        <div className="flex max-w-full items-center gap-2">
          <select
            className="field w-auto min-w-0"
            aria-label={t("visibleFor", { name: folder.name })}
            value={owner ?? ""}
            disabled={busy}
            onChange={(event) => {
              const value = event.target.value === "" ? null : Number(event.target.value);
              if (isNew) setChosen(value);
              else onChange(value);
            }}
          >
            <option value="">{t("everybody")}</option>
            {users.map((user) => (
              <option key={user.id} value={user.id}>
                {t("only", { name: user.username })}
              </option>
            ))}
          </select>
          {isNew ? (
            <Button variant="primary" disabled={busy || folder.problem !== null} onClick={() => onUse(chosen)}>
              {t("use")}
            </Button>
          ) : (
            <IconButton
              label={t("remove", { name: folder.name })}
              size="sm"
              disabled={busy}
              onClick={() => onAsk("folder")}
            >
              <Trash2 size={16} aria-hidden="true" />
            </IconButton>
          )}
        </div>
      </div>
      {folder.problem !== null && <p className="text-sm text-danger">{t(isNew && folder.problem === "not_found" ? "unreadableFolder" : folder.problem)}</p>}
      {!isNew && (hasNodes || folder.backup) && (
        <label className="flex min-h-9 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={folder.backup}
            disabled={busy}
            onChange={(event) => onBackUp(event.target.checked)}
          />
          {t("backup")}
        </label>
      )}
      {folder.missing > 0 && folder.problem === null && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <p className="min-w-0 flex-1 basis-48">{t("missing", { count: count(folder.missing) })}</p>
          <Button disabled={busy} onClick={() => onAsk("missing")}>
            {t("removeMissing")}
          </Button>
        </div>
      )}
    </li>
  );
}
