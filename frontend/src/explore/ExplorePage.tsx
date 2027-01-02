/** What to listen to: mixes made for the user, songs and artists that are not in the library, moods and genres. A tap plays it. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Explore, MoodGroup, NewArtist, YtMusicTrack } from "../lib/types";
import { PlayListButton } from "../player/InstantPlay";
import { Button } from "../ui/Button";
import { Row } from "../ui/Row";
import { Spinner } from "../ui/Spinner";
import { SongList } from "../ytmusic/SongList";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { ListCard } from "./ListCard";
import { messages } from "./messages";
import { ReleaseCard } from "./ReleaseCard";

/** So many songs stand there before the user asks for the others. */
const SONGS_SHOWN = 10;
/** The server says when the page is there; in case that gets lost. */
const ASK_AGAIN_MS = 5000;
const MOODS_STALE_MS = 60 * 60_000;

function TodaysSongs({ songs }: { songs: YtMusicTrack[] }) {
  const t = useT(messages);
  const [all, setAll] = useState(false);
  // The whole list, also when only its beginning is shown: it goes on after the last song one can see.
  const shown = all ? songs.length : SONGS_SHOWN;
  return (
    <section aria-labelledby="explore-songs">
      <div className="mb-3 flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <h2 id="explore-songs">{t("songs")}</h2>
          <p className="text-sm text-text-muted">{t("songsNote")}</p>
        </div>
        <PlayListButton songs={songs} size="md" />
      </div>
      <SongList songs={songs} shown={shown} continuous />
      {songs.length > shown && (
        <Button className="mt-3" onClick={() => setAll(true)}>
          {t("showAll", { count: songs.length })}
        </Button>
      )}
    </section>
  );
}

function ArtistPanel({ artist }: { artist: NewArtist }) {
  const t = useT(messages);
  return (
    <li className="w-[min(20rem,82vw)] shrink-0 snap-start">
      <Link to={`/ytmusic/artists/${artist.channel_id}`} className="flex items-center gap-3 rounded-2xl hover:underline">
        <Thumbnail url={artist.thumbnail_url} className="size-14 rounded-full" />
        <span className="min-w-0">
          <span className="block truncate font-semibold">{artist.name}</span>
          <span className="block truncate text-sm text-text-muted">{t("similarTo", { name: artist.similar_to })}</span>
        </span>
      </Link>
      <div className="mt-2">
        <SongList songs={artist.songs} narrow continuous />
      </div>
    </li>
  );
}

function Moods() {
  const locale = useLocale((state) => state.locale);
  const moods = useQuery({
    queryKey: ["explore", "moods", locale],
    queryFn: () => api.get<MoodGroup[]>(`/api/explore/moods?language=${locale}`),
    staleTime: MOODS_STALE_MS,
  });
  if (moods.isError) {
    return (
      <p className="text-sm text-danger" role="alert">
        {errorMessage(moods.error, locale)}
      </p>
    );
  }
  return moods.data?.map((group) => (
    <section key={group.title}>
      <h2 className="mb-3">{group.title}</h2>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
        {group.moods.map((mood) => (
          <Link
            key={mood.id}
            to={`/explore/moods/${encodeURIComponent(mood.id)}`}
            className="flex min-h-14 min-w-0 items-center rounded-2xl bg-surface-raised px-4 py-2 font-medium hover:bg-surface-hover"
          >
            <span className="line-clamp-2 min-w-0 wrap-anywhere">{mood.title}</span>
          </Link>
        ))}
      </div>
    </section>
  ));
}

export function ExplorePage() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const today = useQuery({
    queryKey: ["explore", "today"],
    queryFn: () => api.get<Explore>("/api/explore"),
    refetchInterval: (query) => (query.state.data?.loading || query.state.data?.lists_loading ? ASK_AGAIN_MS : false),
  });
  const data = today.data;
  const problem = data?.problem ?? today.error;
  const isLoading = today.isPending || data?.loading === true;

  return (
    <div className="page">
      <h1>{t("explore")}</h1>
      {isLoading && (
        <p className="flex items-center gap-3 text-text-muted" role="status">
          <Spinner />
          {t("searching")}
        </p>
      )}
      {problem != null && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(problem, locale)}
        </p>
      )}
      {data && !isLoading && problem == null && data.songs.length === 0 && (
        <div className="space-y-3">
          <p className="text-text-muted">{t("nothingYet")}</p>
          <Link to="/settings/exchange" className="chip w-fit">
            {t("importHistory")}
          </Link>
        </div>
      )}
      {data?.lists && data.lists.length > 0 && (
        <Row title={t("lists")}>
          {data.lists.map((list) => (
            <ListCard key={list.id} list={list} />
          ))}
        </Row>
      )}
      {data?.lists_loading && (
        <p className="flex items-center gap-3 text-text-muted" role="status">
          <Spinner />
          {t("mixing")}
        </p>
      )}
      {data && data.songs.length > 0 && <TodaysSongs songs={data.songs} />}
      {data && data.artists.length > 0 && (
        <Row title={t("artists")}>
          <ul className="flex gap-6">
            {data.artists.map((artist) => (
              <ArtistPanel key={artist.channel_id} artist={artist} />
            ))}
          </ul>
        </Row>
      )}
      {data && data.releases.length > 0 && (
        <Row title={t("releases")}>
          {data.releases.map((release) => (
            <ReleaseCard key={release.browse_id} release={release} />
          ))}
        </Row>
      )}
      <Moods />
    </div>
  );
}
