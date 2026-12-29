/** An album or single that is not in the library, with a button that plays it. */
import { useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useT } from "../i18n";
import { api } from "../lib/api";
import type { NewRelease, YtMusicAlbum } from "../lib/types";
import { useInstant } from "../player/instant";
import { usePlayer } from "../player/store";
import { CoverLink } from "../ui/CoverCard";
import { IconButton } from "../ui/Button";
import { rowCardClass } from "../ui/Row";
import { Spinner } from "../ui/Spinner";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { YTMUSIC_STALE_MS } from "../ytmusic/YtMusicResults";
import { messages } from "./messages";

export function ReleaseCard({ release }: { release: NewRelease }) {
  const t = useT(messages);
  const queryClient = useQueryClient();
  const inParty = usePlayer((state) => state.role === "party");
  const key = `release ${release.browse_id}`;
  const isAsking = useInstant((state) => state.loading === key);
  const { browse_id: id, title } = release;

  function play() {
    void useInstant.getState().playWhenKnown(key, async () => {
      const album = await queryClient.fetchQuery({
        queryKey: ["ytmusic", "album", id],
        queryFn: () => api.get<YtMusicAlbum>(`/api/ytmusic/albums/${encodeURIComponent(id)}`),
        staleTime: YTMUSIC_STALE_MS,
      });
      return album.tracks;
    });
  }

  return (
    <div className={`relative ${rowCardClass}`}>
      <CoverLink
        to={`/ytmusic/albums/${id}`}
        cover={<Thumbnail url={release.thumbnail_url} className="h-full w-full" />}
        title={title}
        subtitle={`${t(`kind_${release.kind}`)} · ${release.artists.join(", ")}`}
      />
      {!inParty && (
        <div className="pointer-events-none absolute inset-x-0 top-0 aspect-square">
          <IconButton
            variant="primary"
            label={t("playNamed", { title })}
            className="pointer-events-auto absolute right-2 bottom-2 shadow-float"
            disabled={isAsking}
            onClick={play}
          >
            {isAsking ? <Spinner /> : <Play size={20} fill="currentColor" aria-hidden="true" />}
          </IconButton>
        </div>
      )}
    </div>
  );
}
