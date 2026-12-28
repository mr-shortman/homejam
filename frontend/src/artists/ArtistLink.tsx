import { Fragment } from "react";
import { Link, type LinkProps } from "react-router";
import type { ArtistRef, Track } from "../lib/types";
import { artistsOf } from "../tracks/artists";

interface ArtistLinkProps extends Omit<LinkProps, "to" | "children"> {
  artist: ArtistRef;
}

/** Name of an artist of the library, leading to its page; also works inside the parent of a `.stretched` button. */
export function ArtistLink({ artist, className = "", ...props }: ArtistLinkProps) {
  return (
    <Link to={`/artists/${artist.id}`} className={`relative hover:underline ${className}`} {...props}>
      {artist.name}
    </Link>
  );
}

interface TrackArtistsProps extends Omit<LinkProps, "to" | "children" | "onClick"> {
  track: Pick<Track, "artist" | "guests">;
  onClick?: (event: React.MouseEvent<HTMLAnchorElement>, artist: ArtistRef) => void;
}

/** All artists of a song, each one a link. The parent cuts them off when they are too long. */
export function TrackArtists({ track, onClick, ...props }: TrackArtistsProps) {
  return artistsOf(track).map((artist, index) => (
    <Fragment key={artist.id}>
      {index > 0 && ", "}
      <ArtistLink artist={artist} onClick={(event) => onClick?.(event, artist)} {...props} />
    </Fragment>
  ));
}
