/** The parts of a row for a song that is not in the library: a title that plays it, and the mark on its cover. */
import { Pause, Play } from "lucide-react";
import { defineMessages, useT } from "../i18n";
import { Spinner } from "../ui/Spinner";
import { useInstant, useIsCurrent, type InstantSong } from "./instant";
import { usePlayer } from "./store";

const messages = defineMessages({
  en: { play: "Play {title}", pause: "Pause {title}" },
  de: { play: "{title} abspielen", pause: "{title} pausieren" },
});

type Song = InstantSong & { youtube_id?: string | null };

/** Fills its positioned row. In a party, which only plays shared songs of the library, it is just the title. */
export function InstantTitle({ song }: { song: Song }) {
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
