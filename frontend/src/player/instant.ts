/**
 * Plays a search result that is not in the library: the server borrows and loads it, like a song of a radio, and
 * answers as soon as it can be played. Then it is a track like any other, on every device and speaker. In a party the song
 * joins the queue, and the server loads it while others play.
 */
import { create } from "zustand";
import { useLocale } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Track } from "../lib/types";
import { partySync } from "../party/sync";
import { useToast } from "../ui/Toast";
import { primeSound } from "./engine";
import { currentTrack, onChoice, usePlayer } from "./store";

export interface InstantSong {
  url: string;
  title: string;
  /** Only of a song of YouTube Music; the server takes the title of a video apart. */
  artists?: string[];
  album?: string | null;
  channel?: string;
  duration_s: number | null;
}

/** One request takes up to eight seconds. */
const MAX_TRIES = 12;

interface InstantState {
  /** The link of the song that will play as soon as it is loaded. */
  loading: string | null;
  /** `now` only matters in a party: otherwise the song waits for its turn. */
  play: (song: InstantSong, now?: boolean) => Promise<void>;
  /** The song that loads is not wanted any more. */
  forget: () => void;
}

/** What the user listens to. Another device may start something else meanwhile, which must not be interrupted. */
function place(): string {
  const { context, role } = usePlayer.getState();
  return `${role === "party"} ${context.type} ${context.id}`;
}

export const useInstant = create<InstantState>()((set, get) => {
  /** Counts what the user chooses: only the last choice plays. */
  let choices = 0;
  const forget = () => {
    choices += 1;
    set({ loading: null });
  };
  onChoice(forget);

  return {
    loading: null,
    forget,
    play: async (song, now = false) => {
      if (get().loading === song.url) return;
      if (usePlayer.getState().role === "party") {
        set({ loading: song.url });
        try {
          await partySync.addSong(song, now);
        } catch (error) {
          useToast.getState().show(errorMessage(error, useLocale.getState().locale));
        } finally {
          if (get().loading === song.url) set({ loading: null });
        }
        return;
      }
      primeSound();
      const choice = ++choices;
      const before = place();
      const isWanted = () => choice === choices && place() === before;
      set({ loading: song.url });
      try {
        for (let tries = 0; tries < MAX_TRIES && isWanted(); tries += 1) {
          const track = await api.post<Track>("/api/instant", { ...song, again: tries > 0 });
          if (track.status !== "ready") continue;
          if (isWanted()) usePlayer.getState().playContext([track], 0, { type: "search", id: null });
          return;
        }
        if (isWanted()) throw new Error("The song takes too long");
      } catch (error) {
        if (isWanted()) useToast.getState().show(errorMessage(error, useLocale.getState().locale));
      } finally {
        if (choice === choices) set({ loading: null });
      }
    },
  };
});

type Source = { url: string; youtube_id?: string | null };

function isFrom(track: Track, song: Source): boolean {
  // A cut has an id of its own.
  return track.soundcloud_url ? track.soundcloud_url === song.url : (track.cut?.source_id ?? track.youtube_id) === song.youtube_id;
}

/** Whether this search result is what plays, or what is paused. */
export function useIsCurrent(song: Source): boolean {
  return usePlayer((state) => {
    const track = currentTrack(state);
    return track !== null && isFrom(track, song);
  });
}

/** Whether the song was tapped and is not there yet. */
export function useIsLoading(song: Source): boolean {
  const asked = useInstant((state) => state.loading === song.url);
  const inQueue = usePlayer(
    ({ role, queue }) => role === "party" && queue.some((track) => track.status !== "ready" && isFrom(track, song)),
  );
  return asked || inQueue;
}
