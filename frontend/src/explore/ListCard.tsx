/** A mix of the day or the list of a week, with the pictures of four of its songs. */
import { Play } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useT } from "../i18n";
import type { ExploreList } from "../lib/types";
import { useInstant } from "../player/instant";
import { useInParty } from "../player/InstantPlay";
import { IconButton } from "../ui/Button";
import { CoverLink } from "../ui/CoverCard";
import { rowCardClass } from "../ui/Row";
import { Spinner } from "../ui/Spinner";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { listQuery, useListTitle } from "./lists";
import { messages } from "./messages";

/** Fills its box. With fewer than four pictures the first one is large. */
export function ListCover({ covers }: { covers: string[] }) {
  if (covers.length < 4) return <Thumbnail url={covers[0] ?? null} className="h-full w-full" />;
  return (
    <span className="grid h-full w-full grid-cols-2">
      {covers.map((url) => (
        <Thumbnail key={url} url={url} className="aspect-square h-full w-full" />
      ))}
    </span>
  );
}

export function ListCard({ list }: { list: ExploreList }) {
  const t = useT(messages);
  const queryClient = useQueryClient();
  const inParty = useInParty();
  const key = `list ${list.id}`;
  const isAsking = useInstant((state) => state.loading === key);
  const title = useListTitle(list);

  function play() {
    void useInstant.getState().playWhenKnown(key, async () => (await queryClient.fetchQuery(listQuery(list.id))).songs);
  }

  return (
    <div className={`relative ${rowCardClass}`}>
      <CoverLink
        to={`/explore/lists/${list.id}`}
        cover={<ListCover covers={list.covers} />}
        title={title}
        subtitle={list.artists.join(", ")}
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
