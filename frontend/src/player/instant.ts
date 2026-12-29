/**
 * Plays a search result that is not in the library: the server borrows and loads it, like a song of a radio, and
 * answers as soon as it can be played. Then it is a track like any other, on every device and speaker.
 */
import { create } from "zustand";
import { useLocale } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Track } from "../lib/types";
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
  play: (song: InstantSong) => Promise<void>;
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
    play: async (song) => {
      if (get().loading === song.url) return;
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

/** Whether this search result is what plays, or what is paused. */
export function useIsCurrent(song: { url: string; youtube_id?: string | null }): boolean {
  return usePlayer((state) => {
    const track = currentTrack(state);
    if (track === null) return false;
    // A cut has an id of its own.
    return track.soundcloud_url ? track.soundcloud_url === song.url : (track.cut?.source_id ?? track.youtube_id) === song.youtube_id;
  });
}
