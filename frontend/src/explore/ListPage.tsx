/** A mix of the day or the songs of a week, to listen to, and to keep all of it as a playlist. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListMusic } from "lucide-react";
import { useParams } from "react-router";
import { useLocale, useT } from "../i18n";
import { api } from "../lib/api";
import type { ExploreListPage, Playlist } from "../lib/types";
import { PlayListButton } from "../player/InstantPlay";
import { MakePlaylistDialog } from "../playlists/MakePlaylistDialog";
import { invalidateTrackCaches } from "../tracks/mutations";
import { Button } from "../ui/Button";
import { DetailHeader } from "../ui/DetailHeader";
import { Spinner } from "../ui/Spinner";
import { SongList } from "../ytmusic/SongList";
import { ExploreError } from "./ExploreError";
import { ListCover } from "./ListCard";
import { listQuery, useListTitle } from "./lists";
import { messages } from "./messages";

export function ListPage() {
  const { id = "" } = useParams<{ id: string }>();
  const list = useQuery(listQuery(id));

  if (list.data) return <List list={list.data} />;
  if (list.isError) return <ExploreError error={list.error} />;
  return (
    <div className="page">
      <Spinner />
    </div>
  );
}

function List({ list }: { list: ExploreListPage }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [makesPlaylist, setMakesPlaylist] = useState(false);
  const make = useMutation({
    mutationFn: (name: string) => api.post<Playlist>(`/api/explore/lists/${list.id}/playlist`, { name }),
    onSuccess: () => invalidateTrackCaches(queryClient),
  });
  const title = useListTitle(list);
  const day = new Date(list.day).toLocaleDateString(locale, { dateStyle: "medium", timeZone: "UTC" });
  return (
    <div className="page">
      <DetailHeader
        cover={<ListCover covers={list.covers} />}
        kind={t("lists")}
        title={title}
        actions={
          <>
            <PlayListButton songs={list.songs} />
            <Button onClick={() => setMakesPlaylist(true)}>
              <ListMusic size={18} aria-hidden="true" />
              {t("makePlaylist")}
            </Button>
          </>
        }
      >
        <p>{list.artists.join(", ")}</p>
        <p>
          {t("songCount", { count: list.songs.length })} · {day}
        </p>
      </DetailHeader>
      <p className="text-sm text-text-muted">{t(list.kind === "day" ? "dayNote" : "weekNote")}</p>
      <SongList songs={list.songs} continuous />
      {makesPlaylist && (
        <MakePlaylistDialog
          title={t("makePlaylist")}
          hint={t("playlistHint")}
          suggestion={`${title} · ${day}`}
          create={make}
          onClose={() => setMakesPlaylist(false)}
        />
      )}
    </div>
  );
}
