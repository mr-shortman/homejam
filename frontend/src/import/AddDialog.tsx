/** "New": the ways to more music besides the search. */
import { useState, type ReactNode } from "react";
import { Disc3, FileMusic, FileText, Link2, Plus, type LucideIcon } from "lucide-react";
import { useNavigate } from "react-router";
import { desktopShell } from "../desktop/shell";
import { defineMessages, useT } from "../i18n";
import { NewPlaylistDialog } from "../playlists/NewPlaylistDialog";
import { Dialog } from "../ui/Dialog";

const messages = defineMessages({
  en: {
    title: "New",
    playlist: "New playlist",
    playlistHint: "Start with an empty one",
    link: "Paste links",
    linkHint: "YouTube, YouTube Music, SoundCloud or a Spotify playlist",
    files: "Upload own music",
    filesHint: "Audio files or whole folders from this device",
    cd: "Import a CD",
    cdHint: "From the drive of this computer, in lossless quality",
    file: "Import from another app",
    fileHint: "Playlists, liked songs and history: Spotify data, CSV, M3U, rekordbox, Homejam and more",
  },
  de: {
    title: "Neu",
    playlist: "Neue Playlist",
    playlistHint: "Leer beginnen",
    link: "Links einfügen",
    linkHint: "YouTube, YouTube Music, SoundCloud oder eine Spotify-Playlist",
    files: "Eigene Musik hochladen",
    filesHint: "Audiodateien oder ganze Ordner von diesem Gerät",
    cd: "CD einlesen",
    cdHint: "Aus dem Laufwerk dieses Computers, in verlustfreier Qualität",
    file: "Aus einer anderen App importieren",
    fileHint: "Playlists, Lieblingssongs und Hörverlauf: Spotify-Daten, CSV, M3U, rekordbox, Homejam und mehr",
  },
});

interface ChoiceProps {
  icon: LucideIcon;
  title: string;
  hint: ReactNode;
  disabled?: boolean;
  onClick: () => void;
}

function Choice({ icon: Icon, title, hint, disabled = false, onClick }: ChoiceProps) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="flex min-h-16 w-full items-center gap-4 rounded-2xl px-3 py-2 text-left hover:bg-surface-raised disabled:opacity-45"
    >
      <Icon size={22} aria-hidden="true" className="shrink-0" />
      <span className="min-w-0">
        <span className="block font-semibold">{title}</span>
        <span className="block text-sm text-text-muted">{hint}</span>
      </span>
    </button>
  );
}

export function AddDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const t = useT(messages);
  const navigate = useNavigate();
  const [playlistOpen, setPlaylistOpen] = useState(false);

  return (
    <>
      <Dialog open={open} onClose={onClose} title={t("title")}>
        <div className="-mx-3">
          <Choice
            icon={Plus}
            title={t("playlist")}
            hint={t("playlistHint")}
            onClick={() => {
              onClose();
              setPlaylistOpen(true);
            }}
          />
          <Choice
            icon={Link2}
            title={t("link")}
            hint={t("linkHint")}
            onClick={() => {
              onClose();
              navigate("/import?add=1");
            }}
          />
          <Choice
            icon={FileMusic}
            title={t("files")}
            hint={t("filesHint")}
            onClick={() => {
              onClose();
              navigate("/import/files");
            }}
          />
          {desktopShell()?.cd !== undefined && (
            <Choice
              icon={Disc3}
              title={t("cd")}
              hint={t("cdHint")}
              onClick={() => {
                onClose();
                navigate("/import/cd");
              }}
            />
          )}
          <Choice
            icon={FileText}
            title={t("file")}
            hint={t("fileHint")}
            onClick={() => {
              onClose();
              navigate("/settings/exchange");
            }}
          />
        </div>
      </Dialog>
      <NewPlaylistDialog open={playlistOpen} onClose={() => setPlaylistOpen(false)} />
    </>
  );
}
