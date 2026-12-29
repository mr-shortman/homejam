/** Artists similar to one of YouTube Music. Only an extra: without an answer the page is complete as well. */
import { useQuery } from "@tanstack/react-query";
import { useT } from "../i18n";
import { api } from "../lib/api";
import type { YtMusicArtistRef } from "../lib/types";
import { Row } from "../ui/Row";
import { ArtistChips } from "./ArtistChips";
import { messages } from "./messages";
import { YTMUSIC_STALE_MS } from "./YtMusicResults";

export function SimilarArtists({ id }: { id: string }) {
  const t = useT(messages);
  const similar = useQuery({
    queryKey: ["ytmusic", "similar", id],
    queryFn: () => api.get<YtMusicArtistRef[]>(`/api/ytmusic/artists/${encodeURIComponent(id)}/similar`),
    staleTime: YTMUSIC_STALE_MS,
    retry: false,
  });

  // As high as the row from the beginning, so that the releases below do not move under the finger.
  if (similar.isPending) return <div className="h-21" aria-hidden="true" />;
  if (similar.isError || similar.data.length === 0) return null;
  return (
    <Row title={t("similarArtists")}>
      <ArtistChips artists={similar.data} />
    </Row>
  );
}
