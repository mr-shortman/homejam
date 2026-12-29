/** The parts of a row for a song that is not in the library: a title that plays it, and the mark on its cover. */
import { Pause, Play, Plus } from "lucide-react";
import { defineMessages, useT } from "../i18n";
import { IconButton } from "../ui/Button";
import { Spinner } from "../ui/Spinner";
import { useInstant, useIsCurrent, useIsLoading, type InstantSong } from "./instant";
import { usePlayer } from "./store";

const messages = defineMessages({
  en: {
    play: "Play {title}",
    pause: "Pause {title}",
    addToParty: "Add {title} to the party",
    playNow: "Play {title} now, for everybody in the party",
  },
  de: {
    play: "{title} abspielen",
    pause: "{title} pausieren",
    addToParty: "{title} zur Party hinzufügen",
    playNow: "{title} jetzt spielen, für alle in der Party",
  },
});

type Song = InstantSong & { youtube_id?: string | null };

function request({ url, title, artists, album, channel, duration_s }: Song): InstantSong {
  return { url, title, artists, album, channel, duration_s };
}

export function useInParty(): boolean {
  return usePlayer((state) => state.role === "party");
}

/** Fills its positioned row. In a party a tap adds the song to the queue of everybody. */
export function InstantTitle({ song }: { song: Song }) {
  const t = useT(messages);
  const play = useInstant((state) => state.play);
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
  const play = useInstant((state) => state.play);
  return (
    <IconButton label={t("playNow", { title: song.title })} onClick={() => void play(request(song), true)}>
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
