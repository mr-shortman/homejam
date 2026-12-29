/** The mixes of YouTube Music for a mood or a genre. */
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { useLocale, useT } from "../i18n";
import { api } from "../lib/api";
import type { MoodPage as MoodPageData } from "../lib/types";
import { CoverLink } from "../ui/CoverCard";
import { Row, rowCardClass } from "../ui/Row";
import { Spinner } from "../ui/Spinner";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { ExploreError } from "./ExploreError";
import { messages } from "./messages";

const STALE_MS = 60 * 60_000;

export function MoodPage() {
  const { id = "" } = useParams<{ id: string }>();
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const mood = useQuery({
    queryKey: ["explore", "mood", id, locale],
    queryFn: () => api.get<MoodPageData>(`/api/explore/moods/${encodeURIComponent(id)}?language=${locale}`),
    staleTime: STALE_MS,
  });

  if (mood.isError) return <ExploreError error={mood.error} />;
  return (
    <div className="page">
      <h1>{mood.data?.title ?? t("explore")}</h1>
      {mood.isPending && <Spinner />}
      {mood.data?.groups.map((group) => (
        <Row key={group.title} title={group.title}>
          {group.mixes.map((mix) => (
            <div key={mix.id} className={rowCardClass}>
              <CoverLink
                to={`/explore/mixes/${mix.id}`}
                cover={<Thumbnail url={mix.thumbnail_url} className="h-full w-full" />}
                title={mix.title}
                subtitle="Mix"
              />
            </div>
          ))}
        </Row>
      ))}
    </div>
  );
}
