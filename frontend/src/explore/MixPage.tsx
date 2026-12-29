/** About 50 songs of a mix of YouTube Music, to listen to and to keep some of them. */
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { useLocale, useT } from "../i18n";
import { api } from "../lib/api";
import type { Mix } from "../lib/types";
import { PlayListButton } from "../player/InstantPlay";
import { DetailHeader } from "../ui/DetailHeader";
import { Spinner } from "../ui/Spinner";
import { SongList } from "../ytmusic/SongList";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { ExploreError } from "./ExploreError";
import { messages } from "./messages";

const STALE_MS = 10 * 60_000;

export function MixPage() {
  const { id = "" } = useParams<{ id: string }>();
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const mix = useQuery({
    queryKey: ["explore", "mix", id, locale],
    queryFn: () => api.get<Mix>(`/api/explore/mixes/${encodeURIComponent(id)}?language=${locale}`),
    staleTime: STALE_MS,
  });

  if (mix.isError) return <ExploreError error={mix.error} />;
  if (mix.isPending) {
    return (
      <div className="page">
        <Spinner />
      </div>
    );
  }
  const { title, description, thumbnail_url: cover, songs } = mix.data;
  return (
    <div className="page">
      <DetailHeader
        cover={<Thumbnail url={cover} className="h-full w-full" />}
        kind={t("mix")}
        title={title}
        actions={<PlayListButton songs={songs} />}
      >
        {description !== null && <p>{description}</p>}
        <p>{t("songCount", { count: songs.length })}</p>
      </DetailHeader>
      <p className="text-sm text-text-muted">{t("mixNote")}</p>
      <SongList songs={songs} continuous />
    </div>
  );
}
