/** Loads the best result of a search in advance, while nothing plays in the party: somebody would wait for it. */
import { useEffect } from "react";
import type { InstantSong } from "../player/instant";
import { partyOf, partySync, useParty } from "./sync";

/** The user has stopped typing and looks at the results. */
export const PREPARE_AFTER_MS = 800;

/** Nothing is left to play, so that the next song that is there starts. */
function isIdle(state: Parameters<typeof partyOf>[0]): boolean {
  const party = partyOf(state);
  if (party === null || party.is_playing) return false;
  return party.entry_id === null || party.position_ms >= (party.duration_ms ?? Infinity);
}

export function usePrepare(song: (InstantSong & { existing_track_id?: number | null }) | undefined): void {
  const idle = useParty(isIdle);
  const url = song === undefined || song.existing_track_id != null ? null : song.url;
  useEffect(() => {
    if (!idle || url === null || song === undefined) return;
    const { title, artists, album, channel, duration_s } = song;
    const timer = window.setTimeout(
      () => partySync.prepare({ url, title, artists, album, channel, duration_s }),
      PREPARE_AFTER_MS,
    );
    return () => window.clearTimeout(timer);
    // The song of a link does not change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idle, url]);
}
