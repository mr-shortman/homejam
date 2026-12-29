/** The parts of a row for a song that is not in the library: a title that plays it, and the mark on its cover. */
import { Pause, Play } from "lucide-react";
import { defineMessages, useT } from "../i18n";
import type { YtMusicTrack } from "../lib/types";
import { Button, type ButtonSize } from "../ui/Button";
import { Spinner } from "../ui/Spinner";
import { musicUrl, playList, useInstant, useIsCurrent, type InstantSong } from "./instant";
import { usePlayer } from "./store";

const messages = defineMessages({
  en: { play: "Play {title}", pause: "Pause {title}", playList: "Play" },
  de: { play: "{title} abspielen", pause: "{title} pausieren", playList: "Abspielen" },
});

type Song = InstantSong & { youtube_id?: string | null };

/**
 * Fills its positioned row. `onPlay` replaces what a tap plays. In a party, which only plays shared songs of the library, it
 * is just the title.
 */
export function InstantTitle({ song, onPlay }: { song: Song; onPlay?: () => void }) {
  const t = useT(messages);
  const play = useInstant((state) => state.play);
  const inParty = usePlayer((state) => state.role === "party");
  const isCurrent = useIsCurrent(song);
  const isPlaying = usePlayer((state) => isCurrent && state.isPlaying);
  const { title } = song;
  if (inParty) return <div className="truncate font-semibold">{title}</div>;
  return (
    <button
      type="button"
      className={`stretched block w-full truncate text-left font-semibold ${isCurrent ? "text-accent" : ""}`}
      title={title}
      aria-label={t(isPlaying ? "pause" : "play", { title })}
      onClick={() => {
        if (isCurrent) usePlayer.getState().toggle();
        else if (onPlay) onPlay();
        else {
          const { url, artists, album, channel, duration_s } = song;
          void play({ url, title, artists, album, channel, duration_s });
        }
      }}
    >
      {title}
    </button>
  );
}

/** Lies over the cover while the song loads. */
export function InstantSpinner({ url }: { url: string }) {
  const isLoading = useInstant((state) => state.loading === url);
  if (!isLoading) return null;
  return (
    <span className="absolute inset-0 flex items-center justify-center rounded-xl bg-surface/70">
      <Spinner />
    </span>
  );
}

/** Lies over the cover of a row that is a `group`: a play button under the mouse, or the circle while the song loads. */
export function InstantMark({ song }: { song: Song }) {
  const isLoading = useInstant((state) => state.loading === song.url);
  const inParty = usePlayer((state) => state.role === "party");
  const isCurrent = useIsCurrent(song);
  const isPlaying = usePlayer((state) => isCurrent && state.isPlaying);
  const Icon = isPlaying ? Pause : Play;
  if (isLoading) return <InstantSpinner url={song.url} />;
  if (inParty) return null;
  return (
    <span
      aria-hidden="true"
      className="absolute inset-0 m-auto flex size-8 items-center justify-center rounded-full bg-accent text-on-accent opacity-0 group-hover:opacity-100 pointer-coarse:hidden"
    >
      <Icon size={14} fill="currentColor" />
    </span>
  );
}

interface PlayListButtonProps {
  songs: YtMusicTrack[];
  size?: ButtonSize;
}

/** Plays a list of YouTube Music from its beginning. A party has no such songs. */
export function PlayListButton({ songs, size = "lg" }: PlayListButtonProps) {
  const t = useT(messages);
  const inParty = usePlayer((state) => state.role === "party");
  const loading = useInstant((state) => state.loading);
  const isLoading = loading !== null && songs.some((song) => song.youtube_id !== null && musicUrl(song.youtube_id) === loading);
  if (inParty) return null;
  return (
    <Button
      variant="primary"
      size={size}
      disabled={songs.every((song) => song.youtube_id === null)}
      onClick={() => playList(songs)}
    >
      {isLoading ? <Spinner className="size-5" /> : <Play size={20} fill="currentColor" aria-hidden="true" />}
      {t("playList")}
    </Button>
  );
}
