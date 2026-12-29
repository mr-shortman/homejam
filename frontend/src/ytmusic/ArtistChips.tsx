/** Artists of YouTube Music next to each other, each with a link to the page that imports them. */
import { Link } from "react-router";
import type { YtMusicArtistRef } from "../lib/types";
import { Thumbnail } from "./Thumbnail";

export function ArtistChips({ artists }: { artists: YtMusicArtistRef[] }) {
  return artists.map((artist) => (
    <Link
      key={artist.channel_id}
      to={`/ytmusic/artists/${artist.channel_id}`}
      className="chip max-w-full shrink-0 pl-1.5!"
    >
      <Thumbnail url={artist.thumbnail_url} className="size-8 rounded-full" />
      <span className="truncate">{artist.name}</span>
    </Link>
  ));
}
