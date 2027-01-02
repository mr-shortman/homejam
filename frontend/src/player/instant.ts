/**
 * Plays a song that is not in the library: the server borrows and loads it, like a song of a radio, and answers as soon
 * as it can be played. Then it is a track like any other, on every device and speaker. After a song of a list the server
 * adds the next ones to the queue, as long as its context is `explore`. In a party the song joins the queue, and the server
 * loads it while others play.
 */
import { create } from "zustand";
import { useLocale } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Track, YtMusicTrack } from "../lib/types";
import { youtubeMusicUrl } from "../lib/youtube";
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
/** The server takes no more. */
const MAX_NEXT = 200;

interface InstantState {
  /** The link of the song that will play as soon as it is loaded. */
  loading: string | null;
  /** `then` are the songs after it in a list. */
  play: (song: InstantSong, then?: YtMusicTrack[]) => Promise<void>;
  /** Adds the song to the queue of a party. `now`: it does not wait for its turn. */
  addToParty: (song: InstantSong, now?: boolean) => Promise<void>;
  /** Plays a list whose songs have to be looked up first; `key` stands in `loading` meanwhile. */
  playWhenKnown: (key: string, songs: () => Promise<YtMusicTrack[]>) => Promise<void>;
  /** The song that loads is not wanted any more. */
  forget: () => void;
}

/** What the user listens to. Another device may start something else meanwhile, which must not be interrupted. */
function place(): string {
  const { context, role } = usePlayer.getState();
  return `${role === "party"} ${context.type} ${context.id}`;
}

/** The songs after the first one of a list, as the server takes them. */
function followers(songs: YtMusicTrack[]) {
  return songs
    .filter((song) => song.artists.length > 0)
    .slice(0, MAX_NEXT)
    .map(({ youtube_id, title, artists, album, duration_s, track }) => ({
      ...(track ? { track_id: track.id } : { youtube_id }),
      title,
      artists,
      album,
      duration_s,
    }));
}

/** Plays a song of the library at once. What follows it in the list comes from the server, like after any other. */
function playTrack(track: Track, then: YtMusicTrack[]): void {
  usePlayer.getState().playContext([track], 0, { type: "explore", id: track.id });
  api.post<void>("/api/instant/then", { track_id: track.id, then: followers(then) }).catch((error: unknown) => {
    useToast.getState().show(errorMessage(error, useLocale.getState().locale));
  });
}

export const useInstant = create<InstantState>()((set, get) => {
  /** Counts what the user chooses: only the last choice plays. */
  let choices = 0;
  const forget = () => {
    choices += 1;
    set({ loading: null });
  };
  onChoice(forget);

  /** Everything before the music plays happens in `run`, which asks `isWanted` before it goes on. */
  async function choose(key: string, run: (isWanted: () => boolean) => Promise<void>): Promise<void> {
    if (get().loading === key) return;
    // A browser only starts the sound inside the tap.
    primeSound();
    const choice = ++choices;
    const before = place();
    const isWanted = () => choice === choices && place() === before;
    set({ loading: key });
    try {
      await run(isWanted);
    } catch (error) {
      if (isWanted()) useToast.getState().show(errorMessage(error, useLocale.getState().locale));
    } finally {
      if (choice === choices) set({ loading: null });
    }
  }

  return {
    loading: null,
    forget,
    addToParty: async (song, now = false) => {
      if (get().loading === song.url) return;
      set({ loading: song.url });
      try {
        await partySync.addSong(song, now);
      } catch (error) {
        useToast.getState().show(errorMessage(error, useLocale.getState().locale));
      } finally {
        if (get().loading === song.url) set({ loading: null });
      }
    },
    playWhenKnown: (key, songs) =>
      choose(key, async (isWanted) => {
        const found = await songs();
        if (isWanted()) playList(found);
      }),
    play: (song, then) =>
      choose(song.url, async (isWanted) => {
        const following = then && followers(then);
        for (let tries = 0; tries < MAX_TRIES && isWanted(); tries += 1) {
          const track = await api.post<Track>("/api/instant", { ...song, again: tries > 0, then: following });
          if (track.status !== "ready") continue;
          const context = then ? ({ type: "explore", id: track.id } as const) : ({ type: "search", id: null } as const);
          if (isWanted()) usePlayer.getState().playContext([track], 0, context);
          return;
        }
        if (isWanted()) throw new Error("The song takes too long");
      }),
  };
});

type Source = { url: string; youtube_id?: string | null; track?: Track | null };

function isFrom(track: Track, song: Source): boolean {
  if (song.track) return track.id === song.track.id;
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

/**
 * Plays a song of a list of YouTube Music, and then the others; without `index` the list from its beginning. While the
 * shuffle is on, the others are all that are left, and "Play" begins with any of them. A party gets only the song that was
 * tapped.
 */
export function playList(songs: YtMusicTrack[], index?: number): void {
  const { shuffle, role } = usePlayer.getState();
  if (role === "party" && index === undefined) return;
  const available = songs.filter((song) => song.track || song.youtube_id !== null);
  const wanted = index === undefined ? undefined : songs[index];
  const first = wanted ? available.indexOf(wanted) : shuffle ? Math.floor(Math.random() * available.length) : 0;
  const song = available[first];
  if (!song) return;
  const then = [...(shuffle ? available.slice(0, first) : []), ...available.slice(first + 1)];
  if (song.track) {
    // A party only adds it to its queue.
    if (role === "party") usePlayer.getState().playContext([song.track], 0, { type: "tracks", id: null });
    else playTrack(song.track, then);
    return;
  }
  if (!song.youtube_id) return;
  const { title, artists, album, duration_s } = song;
  const instant = { url: youtubeMusicUrl(song.youtube_id), title, artists, album, duration_s };
  if (role === "party") {
    void useInstant.getState().addToParty(instant);
    return;
  }
  void useInstant.getState().play(instant, then);
}

/** Whether the song was tapped and is not there yet. */
export function useIsLoading(song: Source): boolean {
  const asked = useInstant((state) => state.loading === song.url);
  const inQueue = usePlayer(
    ({ role, queue }) => role === "party" && queue.some((track) => track.status !== "ready" && isFrom(track, song)),
  );
  return asked || inQueue;
}
