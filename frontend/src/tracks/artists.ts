/** A song has one artist who counts for sorting and albums, and guests. */
import type { ArtistRef, Track } from "../lib/types";

export function artistsOf(track: Pick<Track, "artist" | "guests">): ArtistRef[] {
  return [track.artist, ...(track.guests ?? [])];
}

export function artistNames(track: Pick<Track, "artist" | "guests">): string {
  return artistsOf(track)
    .map((artist) => artist.name)
    .join(", ");
}
