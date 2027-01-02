/** The parts of a row for a song that is not in the library: a title that plays it, and the mark on its cover. */
import { Pause, Play, Plus } from "lucide-react";
import { defineMessages, useT } from "../i18n";
import { youtubeMusicUrl } from "../lib/youtube";
import type { Track, YtMusicTrack } from "../lib/types";
import { partySync } from "../party/sync";
import { Button, IconButton, type ButtonSize } from "../ui/Button";
import { Spinner } from "../ui/Spinner";
import { playList, useInstant, useIsCurrent, useIsLoading, type InstantSong } from "./instant";
import { usePlayer } from "./store";

const messages = defineMessages({
  en: {
    playList: "Play",
    play: "Play {title}",
    pause: "Pause {title}",
    addToParty: "Add {title} to the party",
    playNow: "Play {title} now, for everybody in the party",
  },
  de: {
    playList: "Abspielen",
    play: "{title} abspielen",
    pause: "{title} pausieren",
    addToParty: "{title} zur Party hinzufügen",
    playNow: "{title} jetzt spielen, für alle in der Party",
  },
});

type Song = InstantSong & { youtube_id?: string | null; track?: Track | null };

function request({ url, title, artists, album, channel, duration_s }: Song): InstantSong {
  return { url, title, artists, album, channel, duration_s };
}

/** Adds the song to the queue of everybody. One of the library needs no search. */
function add(song: Song, now = false): void {
  if (!song.track) void useInstant.getState().addToParty(request(song), now);
  else if (now) void partySync.playNow(song.track);
  else usePlayer.getState().playContext([song.track], 0, { type: "tracks", id: null });
}

export function useInParty(): boolean {
  return usePlayer((state) => state.role === "party");
}

/**
 * Fills its positioned row. `onPlay` replaces what a tap plays. In a party a tap adds the song to the queue of everybody.
 */
export function InstantTitle({ song, onPlay }: { song: Song; onPlay?: () => void }) {
  const t = useT(messages);
  const { play } = useInstant.getState();
  const inParty = useInParty();
  const isCurrent = useIsCurrent(song);
  const isPlaying = usePlayer((state) => isCurrent && state.isPlaying);
  const { title } = song;
  const adds = inParty && !isCurrent;
  return (
    <button
      type="button"
      className={`stretched block w-full truncate text-left font-semibold ${isCurrent ? "text-accent" : ""}`}
      title={title}
      aria-label={t(adds ? "addToParty" : isPlaying ? "pause" : "play", { title })}
      onClick={() => {
        if (isCurrent) usePlayer.getState().toggle();
        else if (inParty) add(song);
        else if (onPlay) onPlay();
        else void play(request(song));
      }}
    >
      {title}
    </button>
  );
}

/** Only in a party, where a tap on the song does not play it at once. */
export function PlayNowButton({ song }: { song: Song }) {
  const t = useT(messages);
  return (
    <IconButton label={t("playNow", { title: song.title })} onClick={() => add(song, true)}>
      <Play size={18} fill="currentColor" aria-hidden="true" />
    </IconButton>
  );
}

/** Lies over the cover while the song loads. */
export function InstantSpinner({ song }: { song: Song }) {
  const isLoading = useIsLoading(song);
  if (!isLoading) return null;
  return (
    <span className="absolute inset-0 flex items-center justify-center rounded-xl bg-surface/70">
      <Spinner />
    </span>
  );
}

/** Lies over the cover of a row that is a `group`: what a tap does under the mouse, or the circle while the song loads. */
export function InstantMark({ song }: { song: Song }) {
  const isLoading = useIsLoading(song);
  const inParty = useInParty();
  const isCurrent = useIsCurrent(song);
  const isPlaying = usePlayer((state) => isCurrent && state.isPlaying);
  const Icon = isPlaying ? Pause : inParty && !isCurrent ? Plus : Play;
  if (isLoading) return <InstantSpinner song={song} />;
  return (
    <span
      aria-hidden="true"
      className="absolute inset-0 m-auto flex size-8 items-center justify-center rounded-full bg-accent text-on-accent opacity-0 group-hover:opacity-100 pointer-coarse:hidden"
    >
      <Icon size={Icon === Plus ? 18 : 14} fill="currentColor" />
    </span>
  );
}

interface PlayListButtonProps {
  songs: YtMusicTrack[];
  size?: ButtonSize;
}

/** Plays a list of YouTube Music from its beginning. A party gets single songs only. */
export function PlayListButton({ songs, size = "lg" }: PlayListButtonProps) {
  const t = useT(messages);
  const inParty = useInParty();
  const loading = useInstant((state) => state.loading);
  const isLoading = loading !== null && songs.some((song) => song.youtube_id !== null && youtubeMusicUrl(song.youtube_id) === loading);
  if (inParty) return null;
  return (
    <Button
      variant="primary"
      size={size}
      disabled={songs.every((song) => !song.track && song.youtube_id === null)}
      onClick={() => playList(songs)}
    >
      {isLoading ? <Spinner className="size-5" /> : <Play size={20} fill="currentColor" aria-hidden="true" />}
      {t("playList")}
    </Button>
  );
}
