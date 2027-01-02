import { Check, Plus } from "lucide-react";
import { useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { formatDuration } from "../lib/format";
import type { YtMusicTrack } from "../lib/types";
import { youtubeMusicUrl } from "../lib/youtube";
import { playList } from "../player/instant";
import { InstantMark, InstantTitle, PlayNowButton, useInParty } from "../player/InstantPlay";
import { Cover } from "../tracks/Cover";
import { coverId } from "../tracks/coverId";
import { IconButton } from "../ui/Button";
import { Spinner } from "../ui/Spinner";
import { useToast } from "../ui/Toast";
import { ArtistNames } from "./ArtistNames";
import { messages } from "./messages";
import { useImportSong } from "./mutations";
import { Thumbnail } from "./Thumbnail";

interface SongRowProps {
  song: YtMusicTrack;
  number?: number;
  onPlay?: () => void;
}

function SongRow({ song, number, onPlay }: SongRowProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const show = useToast((state) => state.show);
  const importSong = useImportSong();
  const inParty = useInParty();
  const { youtube_id: youtubeId } = song;
  const album = number === undefined ? song.album : null;
  const instant = youtubeId === null ? null : { ...song, url: youtubeMusicUrl(youtubeId) };
  const mark = instant && <InstantMark song={instant} />;

  return (
    <li className={`group relative rounded-2xl py-1 pr-1 hover:bg-surface-raised md:pl-2 ${youtubeId === null ? "opacity-50" : ""}`}>
      <div className="flex items-center gap-3">
        {number === undefined ? (
          <span className="relative shrink-0">
            {song.track ? (
              <Cover id={coverId(song.track)} size={120} className="size-11.5" />
            ) : (
              <Thumbnail url={song.thumbnail_url} className="size-11.5 rounded-xl" />
            )}
            {mark}
          </span>
        ) : (
          <span className="relative flex size-8 shrink-0 items-center justify-center text-text-muted tabular-nums">
            {number}
            {mark}
          </span>
        )}
        <div className="min-w-0 flex-1">
          {instant ? <InstantTitle song={instant} onPlay={onPlay} /> : <div className="truncate font-semibold">{song.title}</div>}
          <div className="truncate text-sm text-text-muted">
            <ArtistNames of={song} />
            {song.artists.length > 0 && album && " · "}
            {album}
          </div>
        </div>
        {song.duration_s !== null && (
          <span className="shrink-0 text-sm text-text-muted tabular-nums">{formatDuration(song.duration_s)}</span>
        )}
        {inParty && instant && (
          <span className="relative -mr-3 shrink-0">
            <PlayNowButton song={instant} />
          </span>
        )}
        <span className="relative flex size-11 shrink-0 items-center justify-center">
          {youtubeId === null ? (
            <span className="sr-only">{t("unavailable")}</span>
          ) : song.existing_track_id !== null ? (
            <Check size={20} className="text-accent" role="img" aria-label={t("inLibrary")} />
          ) : importSong.isPending ? (
            <Spinner />
          ) : (
            <IconButton
              variant="tonal"
              label={t("downloadNamed", { title: song.title })}
              onClick={() =>
                importSong.mutate(youtubeId, {
                  onSuccess: () => show(t("songStarted", { title: song.title })),
                })
              }
            >
              <Plus size={20} aria-hidden="true" />
            </IconButton>
          )}
        </span>
      </div>
      {importSong.isError && (
        <p className="mt-1 text-xs text-danger" role="alert">
          {errorMessage(importSong.error, locale)}
        </p>
      )}
    </li>
  );
}

interface SongListProps {
  songs: YtMusicTrack[];
  /** Shows album positions instead of covers. */
  numbered?: boolean;
  /** After a song the next ones of the list play. */
  continuous?: boolean;
  /** Always one column. */
  narrow?: boolean;
  /** So many of the songs stand there; the others follow only when the list plays. */
  shown?: number;
}

/** YouTube Music songs, each with a download button. */
export function SongList({ songs, numbered = false, continuous = false, narrow = false, shown }: SongListProps) {
  return (
    <ul className={numbered || narrow ? "" : "grid grid-cols-1 gap-x-6 xl:grid-cols-2"}>
      {songs.slice(0, shown).map((song, index) => (
        <SongRow
          key={song.track?.id ?? song.youtube_id ?? `row-${index}`}
          song={song}
          number={numbered ? index + 1 : undefined}
          onPlay={continuous ? () => playList(songs, index) : undefined}
        />
      ))}
    </ul>
  );
}
