import { waitFor } from "@testing-library/react";
import { chooseSongSource, DIRECT_WAIT_MS, resetDirect, setDirectAvailable } from "./direct";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkConnection, useConnection } from "../lib/connection";
import type { PlayerContext, Track } from "../lib/types";
import { mockFetch } from "../test/render";
import { useCrossfade } from "./crossfade";
import { AudioEngine } from "./engine";
import { useNormalization } from "./normalization";
import { resetPlayer, usePlayer } from "./store";

function track(id: number, overrides: Partial<Track> = {}): Track {
  return {
    id,
    youtube_id: `vid0000000${id}`,
    soundcloud_url: null,
    uploaded: false,
    private: false,
    title: `Song ${id}`,
    artist: { id: 1, name: "Artist" },
    album: null,
    year: null,
    duration_s: 180,
    status: "ready",
    error_code: null,
    error: null,
    has_cover: false,
    cover_color: null,
    gain_db: null,
    added_by: null,
    added_at: "2026-01-01T00:00:00Z",
    liked: false,
    can_delete: false,
    can_make_private: false,
    ...overrides,
  };
}

const ctx: PlayerContext = { type: "tracks", id: null };

class FakeAudio {
  private source = "";
  canPlayType = vi.fn(() => "probably");
  load = vi.fn();
  srcHistory: string[] = [];
  currentTime = 0;
  duration = Number.NaN;
  volume = 1;
  preload = "";
  paused = true;
  ended = false;
  error: { code: number } | null = null;
  playCalls = 0;
  pauseCalls = 0;
  playResult: () => Promise<void> = () => Promise.resolve();
  readyState = 4;
  readonly NETWORK_IDLE = 1;
  readonly HAVE_ENOUGH_DATA = 4;
  networkState = 2;
  /** In one piece from the beginning. */
  bufferedTo = 0;
  listeners = new Map<string, Set<EventListener>>();

  get src(): string {
    return this.source;
  }

  set src(value: string) {
    this.source = value;
    this.srcHistory.push(value);
  }

  get buffered() {
    return { length: this.bufferedTo > 0 ? 1 : 0, start: () => 0, end: () => this.bufferedTo };
  }

  play(): Promise<void> {
    this.playCalls += 1;
    this.paused = false;
    return this.playResult();
  }

  pause(): void {
    this.pauseCalls += 1;
    this.paused = true;
  }

  addEventListener(type: string, listener: EventListener): void {
    const list = this.listeners.get(type) ?? new Set<EventListener>();
    list.add(listener);
    this.listeners.set(type, list);
  }

  removeEventListener(type: string, listener: EventListener): void {
    this.listeners.get(type)?.delete(listener);
  }

  dispatch(type: string): void {
    const event = new Event(type);
    Object.defineProperty(event, "currentTarget", { value: this, configurable: true });
    for (const listener of [...(this.listeners.get(type) ?? [])]) {
      listener.call(this, event);
    }
  }
}

function setupEngine(options?: { singleElement: boolean }) {
  const audios: FakeAudio[] = [];
  const engine = new AudioEngine(
    () => {
      const audio = new FakeAudio();
      audios.push(audio);
      return audio as unknown as HTMLAudioElement;
    },
    options,
  );
  engine.start();
  return { audios, engine };
}

beforeEach(() => {
  resetPlayer();
  useNormalization.getState().setEnabled(false);
  useCrossfade.getState().setSeconds(0);
  useConnection.setState({ online: true });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("AudioEngine", () => {
  it("lets Safari play later what a tap asked for, without losing the paused song", () => {
    const { audios, engine } = setupEngine({ singleElement: true });
    const audio = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    engine.prime();
    expect(audio.load).not.toHaveBeenCalled();
    usePlayer.getState().pause();
    usePlayer.getState().setPosition(42_000);
    engine.prime();
    engine.prime();
    expect(audio.load).toHaveBeenCalledTimes(1);
    audio.currentTime = 0;
    audio.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(42_000);
    audio.dispatch("loadedmetadata");
    expect(audio.currentTime).toBe(42);
    engine.stop();
  });

  it("uses a native FLAC stream and retries the same position in AAC on a decoder error", () => {
    const { audios, engine } = setupEngine();
    const audio = audios[0]!;
    const source_audio = {
      codec: "flac", sample_rate: 44100, bit_depth: 16, channels: 2, bitrate_kbps: null,
      size_bytes: 55555, lossless: true, flac: true,
    };
    usePlayer.getState().playContext([track(1, { source_audio })], 0, ctx);
    expect(audio.src).toContain("/stream.flac?v=vid00000001");
    usePlayer.getState().setPosition(15000);
    audio.dispatch("error");
    expect(audio.src).toContain("/stream?v=vid00000001");
    audio.dispatch("loadedmetadata");
    expect(audio.currentTime).toBe(15);
    expect(usePlayer.getState().index).toBe(0);
    audio.canPlayType.mockReturnValue("");
    usePlayer.getState().playContext([track(2, { source_audio })], 0, ctx);
    expect(audio.src).toContain("/stream?v=vid00000002");
    engine.stop();
  });

  describe("with a node that sends songs", () => {
    beforeEach(() => {
      resetDirect();
      setDirectAvailable(true);
    });
    afterEach(() => setDirectAvailable(false));

    it("goes on from the server at the same position when the way to the node breaks", () => {
      const { audios, engine } = setupEngine();
      const audio = audios[0]!;
      usePlayer.getState().playContext([track(1)], 0, ctx);
      expect(audio.src).toContain("/stream?v=vid00000001&direct=1");
      usePlayer.getState().setPosition(15000);
      audio.dispatch("error");
      expect(audio.src).toContain("/stream?v=vid00000001");
      expect(audio.src).not.toContain("direct");
      audio.dispatch("loadedmetadata");
      expect(audio.currentTime).toBe(15);
      // The next song gets its chance, until it fails again and again.
      for (const id of [2, 3]) {
        usePlayer.getState().playContext([track(id)], 0, ctx);
        expect(audio.src).toContain("&direct=1");
        audio.dispatch("error");
      }
      usePlayer.getState().playContext([track(4)], 0, ctx);
      expect(audio.src).not.toContain("direct");
      engine.stop();
    });

    it("says which source this device wants first, also after one that failed", () => {
      const { audios, engine } = setupEngine();
      const audio = audios[0]!;
      chooseSongSource("3");
      usePlayer.getState().playContext([track(1)], 0, ctx);
      expect(audio.src).toContain("&direct=1&prefer=3");
      audio.dispatch("error");
      expect(audio.src).not.toContain("direct");
      chooseSongSource("server");
      usePlayer.getState().playContext([track(2), track(1)], 0, ctx);
      expect(audio.src).toContain("&direct=1&prefer=server");
      usePlayer.getState().next();
      expect(audios.some((one) => one.src.endsWith("v=vid00000001&direct=1&prefer=server"))).toBe(true);
      chooseSongSource("auto");
      engine.stop();
    });

    describe("and a lossless song", () => {
      const source_audio = {
        codec: "flac", sample_rate: 44100, bit_depth: 16, channels: 2, bitrate_kbps: null,
        size_bytes: 55555, lossless: true, flac: true,
      };

      it("takes AAC from a node when the server has no room for FLAC", () => {
        const { audios, engine } = setupEngine();
        const audio = audios[0]!;
        // More often than a broken node would be forgiven.
        for (const id of [1, 2, 3, 4]) {
          usePlayer.getState().playContext([track(id, { source_audio })], 0, ctx);
          expect(audio.src).toContain(`/${id}/stream.flac?v=vid0000000${id}&direct=1`);
          audio.dispatch("error");
          expect(audio.src).toContain(`/${id}/stream?v=vid0000000${id}&direct=1`);
          audio.dispatch("playing");
        }
        engine.stop();
      });

      it("gets FLAC from the server when nothing comes from the node", () => {
        const { audios, engine } = setupEngine();
        const audio = audios[0]!;
        usePlayer.getState().playContext([track(1, { source_audio })], 0, ctx);
        const addresses = [audio.src];
        for (let attempt = 0; attempt < 3; attempt += 1) {
          audio.dispatch("error");
          addresses.push(audio.src);
        }
        expect(addresses.map((address) => address.replace(/^.*\/1\//, ""))).toEqual([
          "stream.flac?v=vid00000001&direct=1",
          "stream?v=vid00000001&direct=1",
          "stream.flac?v=vid00000001",
          "stream?v=vid00000001",
        ]);
        engine.stop();
      });
    });

    it("does not wait for a node that is gone", () => {
      vi.useFakeTimers();
      const { audios, engine } = setupEngine();
      const audio = audios[0]!;
      audio.readyState = 0;
      usePlayer.getState().playContext([track(1)], 0, ctx);
      vi.advanceTimersByTime(DIRECT_WAIT_MS + 1);
      expect(audio.src).not.toContain("direct");
      engine.stop();
      vi.useRealTimers();
    });

    it("blames a node only for songs that the server would get from one", async () => {
      vi.useFakeTimers();
      let way: string | null = null;
      const asked: string[] = [];
      vi.stubGlobal("fetch", (address: string) => {
        asked.push(String(address).replace(/^https?:\/\/[^/]+/, ""));
        return Promise.resolve(new Response(JSON.stringify({ url: way }), { headers: { "Content-Type": "application/json" } }));
      });
      const { audios, engine } = setupEngine();
      const audio = audios[0]!;
      audio.readyState = 0;
      async function waitInVain(id: number) {
        usePlayer.getState().playContext([track(id)], 0, ctx);
        const { src } = audio;
        await vi.advanceTimersByTimeAsync(DIRECT_WAIT_MS + 1);
        expect(audio.src).not.toContain("direct");
        return src;
      }
      // The server converts these.
      for (const id of [1, 2, 3, 4]) expect(await waitInVain(id)).toContain("&direct=1");
      expect(asked[0]).toBe("/api/tracks/1/direct?lossless=false");
      way = "https://node.example/m/1/vid.m4a";
      for (const id of [5, 6, 7]) expect(await waitInVain(id)).toContain("&direct=1");
      expect(await waitInVain(8)).not.toContain("direct");
      engine.stop();
      vi.useRealTimers();
    });

    it("does not wait for it either when the song was loaded ahead for a skip", () => {
      vi.useFakeTimers();
      const { audios, engine } = setupEngine();
      const [first, spare] = audios as [FakeAudio, FakeAudio];
      usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
      Object.assign(first, { duration: 180, currentTime: 2, bufferedTo: 60 });
      first.dispatch("timeupdate");
      expect(spare.src).toContain("&direct=1");
      spare.readyState = 0;
      usePlayer.getState().next();
      vi.advanceTimersByTime(DIRECT_WAIT_MS + 1);
      expect(spare.src).toContain("/2/stream");
      expect(spare.src).not.toContain("direct");
      engine.stop();
      vi.useRealTimers();
    });
  });

  describe("when the next track cannot be loaded ahead", () => {
    const source_audio = {
      codec: "flac", sample_rate: 44100, bit_depth: 16, channels: 2, bitrate_kbps: null,
      size_bytes: 55555, lossless: true, flac: true,
    };

    function failAhead(next: Track) {
      const { audios, engine } = setupEngine();
      const [first, spare] = audios as [FakeAudio, FakeAudio];
      usePlayer.getState().playContext([track(1), next], 0, ctx);
      first.duration = 100;
      first.currentTime = 90;
      first.dispatch("timeupdate");
      spare.error = { code: 4 };
      spare.dispatch("error");
      return { first, spare, engine };
    }

    it("loads it ahead in AAC when the FLAC stream failed", () => {
      const { first, spare, engine } = failAhead(track(2, { source_audio }));
      expect(spare.src).toContain("/2/stream.flac?");
      first.dispatch("timeupdate");
      expect(spare.src).toContain("/2/stream?");
      // A new source clears the error, as in a browser.
      spare.error = null;
      first.dispatch("ended");
      expect(usePlayer.getState().index).toBe(1);
      expect(spare.playCalls).toBe(1);
      expect(spare.srcHistory).toHaveLength(2);
      engine.stop();
    });

    it("loads it again when it is its turn instead of playing the broken element", () => {
      const { first, spare, engine } = failAhead(track(2));
      first.dispatch("timeupdate");
      expect(spare.srcHistory).toHaveLength(1);
      first.dispatch("ended");
      expect(first.src).toContain("/2/stream?");
      expect(first.playCalls).toBe(2);
      expect(spare.playCalls).toBe(0);
      engine.stop();
    });

    it("uses FLAC again once the connection is back", () => {
      const { first, spare, engine } = failAhead(track(2, { source_audio }));
      useConnection.setState({ online: false });
      useConnection.setState({ online: true });
      spare.error = null;
      first.dispatch("ended");
      expect(usePlayer.getState().index).toBe(1);
      expect([first, spare].some((audio) => audio.src.includes("/2/stream.flac?") && audio.playCalls > 0)).toBe(true);
      engine.stop();
    });
  });

  it("sets the stream URL and volume when the current track changes", () => {
    const { audios, engine } = setupEngine();
    usePlayer.getState().setVolume(0.5);
    usePlayer.getState().playContext([track(1)], 0, ctx);
    expect(audios[0]!.src.endsWith("/api/tracks/1/stream?v=vid00000001")).toBe(true);
    expect(audios[0]!.volume).toBe(0.5);
    expect(audios[0]!.playCalls).toBe(1);
    engine.stop();
  });

  it("preloads the next track once at 80 % and swaps elements on next", () => {
    const { audios, engine } = setupEngine();
    const [current, preload] = audios;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    expect(current!.src.endsWith("/api/tracks/1/stream?v=vid00000001")).toBe(true);
    expect(current!.srcHistory).toHaveLength(1);

    current!.duration = 100;
    current!.currentTime = 80;
    current!.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(80000);
    expect(preload!.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    expect(preload!.srcHistory).toHaveLength(1);

    current!.currentTime = 85;
    current!.dispatch("timeupdate");
    expect(preload!.srcHistory).toHaveLength(1);

    usePlayer.getState().next();
    expect(usePlayer.getState().index).toBe(1);
    expect(audios[1]!.srcHistory).toHaveLength(1);
    expect(audios[0]!.srcHistory).toHaveLength(1);
    expect(audios[1]!.playCalls).toBe(1);
    expect(audios[0]!.pauseCalls).toBeGreaterThan(0);
    engine.stop();
  });

  describe("early in a track", () => {
    function early(state: Partial<FakeAudio>) {
      const { audios, engine } = setupEngine();
      const [current, spare] = audios as [FakeAudio, FakeAudio];
      usePlayer.getState().playContext([track(1), track(2), track(3)], 0, ctx);
      Object.assign(current, { duration: 180, currentTime: 2, ...state });
      current.dispatch("timeupdate");
      return { current, spare, engine };
    }

    afterEach(() => {
      Reflect.deleteProperty(navigator, "connection");
    });

    it("loads the next track for a skip once the current one has a reserve", () => {
      const { current, spare, engine } = early({ bufferedTo: 15 });
      expect(spare.srcHistory).toHaveLength(0);
      current.bufferedTo = 22;
      current.dispatch("timeupdate");
      expect(spare.src).toContain("/2/stream?");
      expect(spare.preload).toBe("auto");

      usePlayer.getState().next();
      expect(spare.playCalls).toBe(1);
      // The one after it waits until this one has its reserve.
      expect(current.src).toContain("/1/stream?");
      Object.assign(spare, { duration: 180, currentTime: 1, bufferedTo: 60 });
      spare.dispatch("timeupdate");
      expect(current.src).toContain("/3/stream?");
      engine.stop();
    });

    it("takes the browser's word that it has loaded enough", () => {
      const { spare, engine } = early({ bufferedTo: 14, networkState: 1 });
      expect(spare.src).toContain("/2/stream?");
      engine.stop();
    });

    it("counts a track that is loaded to its end", () => {
      const { spare, engine } = early({ duration: 12, currentTime: 1, bufferedTo: 11.9 });
      expect(spare.src).toContain("/2/stream?");
      engine.stop();
    });

    it("loads another track when the queue changes", () => {
      const { current, spare, engine } = early({ bufferedTo: 60 });
      usePlayer.getState().playNext([track(4)]);
      current.dispatch("timeupdate");
      expect(spare.src).toContain("/4/stream?");
      engine.stop();
    });

    it("loads only the beginning with a data plan, and the rest shortly before it begins", () => {
      Object.defineProperty(navigator, "connection", { value: { type: "cellular" }, configurable: true });
      const { current, spare, engine } = early({ bufferedTo: 60 });
      expect(spare.src).toContain("/2/stream?");
      expect(spare.preload).toBe("metadata");
      current.currentTime = 170;
      current.dispatch("timeupdate");
      expect(spare.preload).toBe("auto");
      expect(spare.srcHistory).toHaveLength(1);
      engine.stop();
    });

    it("loads the rest of a beginning when the track is skipped to", () => {
      Object.defineProperty(navigator, "connection", { value: { saveData: true }, configurable: true });
      const { spare, engine } = early({ bufferedTo: 60 });
      expect(spare.preload).toBe("metadata");
      usePlayer.getState().next();
      expect(spare.preload).toBe("auto");
      expect(spare.playCalls).toBe(1);
      engine.stop();
    });
  });

  it("moves to the next track on ended and error events", async () => {
    mockFetch({ "GET /api/health": () => ({ status: "ok" }) });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2), track(3)], 0, ctx);
    current.dispatch("ended");
    expect(usePlayer.getState().index).toBe(1);
    expect(current.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(2));
    expect(current.src.endsWith("/api/tracks/3/stream?v=vid00000003")).toBe(true);
    engine.stop();
  });

  it("keeps position and duration at the end after the last track ends and ignores trailing timeupdate", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    current.duration = 180;
    current.dispatch("loadedmetadata");
    expect(usePlayer.getState().durationMs).toBe(180000);
    usePlayer.setState({ positionMs: 180000 });

    current.currentTime = 180;
    current.ended = true;
    current.dispatch("ended");
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().isPlaying).toBe(false);
    expect(usePlayer.getState().positionMs).toBe(180000);
    expect(usePlayer.getState().durationMs).toBe(180000);

    current.dispatch("timeupdate"); // trailing event, currentTime still at the duration
    expect(usePlayer.getState().positionMs).toBe(180000);
    engine.stop();
  });

  it("restarts the current track on ended with repeat one", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    usePlayer.setState({ repeat: "one", positionMs: 180000 });
    current.currentTime = 180;
    current.dispatch("ended");
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().positionMs).toBe(0);
    expect(usePlayer.getState().isPlaying).toBe(true);
    expect(current.currentTime).toBe(0);
    expect(current.playCalls).toBe(2);
    engine.stop();
  });

  it("sets position, duration and applies seeks", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    current.duration = 123.4;
    current.dispatch("loadedmetadata");
    expect(usePlayer.getState().durationMs).toBe(123400);
    current.dispatch("durationchange");
    current.currentTime = 12.5;
    current.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(12500);

    usePlayer.getState().seek(5000);
    expect(current.currentTime).toBe(5);
    expect(usePlayer.getState().seekRequest).toBeNull();
    engine.stop();
  });

  it("does not go back when the length of a preloaded track is corrected while the page was asleep", () => {
    const { audios, engine } = setupEngine();
    const [first, second] = audios;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    first!.duration = 100;
    first!.currentTime = 90;
    first!.dispatch("timeupdate");
    usePlayer.getState().next();
    expect(second!.playCalls).toBe(1);
    second!.currentTime = 5;
    second!.dispatch("timeupdate");
    // Nothing told the page about these 40 seconds.
    second!.currentTime = 45;
    second!.duration = 181;
    second!.dispatch("durationchange");
    expect(second!.currentTime).toBe(45);
    engine.stop();
  });

  it("seeks to the restored position after loadedmetadata and stays paused", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.setState({ queue: [track(5)], index: 0, positionMs: 30000, isPlaying: false, context: ctx });
    expect(current.src.endsWith("/api/tracks/5/stream?v=vid00000005")).toBe(true);
    expect(current.playCalls).toBe(0);
    current.dispatch("loadedmetadata");
    expect(current.currentTime).toBe(30);
    current.dispatch("loadedmetadata"); // only once per track
    expect(current.currentTime).toBe(30);
    engine.stop();
  });

  it("turns louder tracks down when normalization is enabled", () => {
    const { audios, engine } = setupEngine();
    useNormalization.getState().setEnabled(true);
    usePlayer.getState().playContext([track(1, { gain_db: -6 })], 0, ctx);
    expect(audios[0]!.volume).toBeCloseTo(0.501, 3);
    useNormalization.getState().setEnabled(false);
    expect(audios[0]!.volume).toBe(1);
    engine.stop();
  });

  it("uses one element without preloading on iOS", () => {
    const { audios, engine } = setupEngine({ singleElement: true });
    expect(audios).toHaveLength(1);
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    expect(audios).toHaveLength(1);
    expect(current.src.endsWith("/api/tracks/1/stream?v=vid00000001")).toBe(true);

    current.duration = 100;
    current.currentTime = 80;
    current.dispatch("timeupdate");
    expect(audios).toHaveLength(1);
    expect(current.srcHistory).toHaveLength(1);

    current.currentTime = 100;
    current.ended = true;
    current.dispatch("ended");
    expect(current.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    expect(current.playCalls).toBe(2);
    expect(current.paused).toBe(false);
    engine.stop();
  });

  it("ignores stale timeupdate and durationchange after next on the single-element path", () => {
    const { audios, engine } = setupEngine({ singleElement: true });
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    current.duration = 100;
    current.currentTime = 80;
    current.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(80000);

    usePlayer.getState().next();
    expect(usePlayer.getState().index).toBe(1);
    expect(usePlayer.getState().positionMs).toBe(0);

    current.currentTime = 100; // the previous track's end, reported while the new track loads
    current.dispatch("timeupdate");
    current.duration = 100;
    current.dispatch("durationchange");
    expect(usePlayer.getState().positionMs).toBe(0);
    expect(usePlayer.getState().durationMs).toBe(0);

    current.duration = 200; // the new track's duration
    current.dispatch("loadedmetadata");
    expect(usePlayer.getState().durationMs).toBe(200000);
    expect(usePlayer.getState().positionMs).toBe(0);

    current.currentTime = 5;
    current.dispatch("timeupdate"); // a real update of the new track
    expect(usePlayer.getState().positionMs).toBe(5000);
    engine.stop();
  });

  it("sets isPlaying to false when play() is rejected", async () => {
    const { audios, engine } = setupEngine();
    audios[0]!.playResult = () => Promise.reject(new Error("blocked"));
    usePlayer.getState().playContext([track(1)], 0, ctx);
    await Promise.resolve();
    await Promise.resolve();
    expect(usePlayer.getState().isPlaying).toBe(false);
    engine.stop();
  });

  it("keeps isPlaying when play() rejects with AbortError or NotSupportedError", async () => {
    for (const name of ["AbortError", "NotSupportedError"]) {
      resetPlayer();
      const { audios, engine } = setupEngine();
      audios[0]!.playResult = () => Promise.reject(new DOMException("rejected", name));
      usePlayer.getState().playContext([track(1)], 0, ctx);
      await Promise.resolve();
      await Promise.resolve();
      expect(usePlayer.getState().isPlaying).toBe(true);
      engine.stop();
    }
  });

  it("sets isPlaying to false when play() rejects with NotAllowedError", async () => {
    const { audios, engine } = setupEngine();
    audios[0]!.playResult = () => Promise.reject(new DOMException("blocked", "NotAllowedError"));
    usePlayer.getState().playContext([track(1)], 0, ctx);
    await Promise.resolve();
    await Promise.resolve();
    expect(usePlayer.getState().isPlaying).toBe(false);
    engine.stop();
  });

  it("pauses the store when the current element is paused from outside", () => {
    const { audios, engine } = setupEngine();
    const [current, preload] = audios;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    expect(usePlayer.getState().isPlaying).toBe(true);

    preload!.paused = true;
    preload!.dispatch("pause");
    expect(usePlayer.getState().isPlaying).toBe(true);

    current!.paused = true;
    current!.ended = true;
    current!.dispatch("pause");
    expect(usePlayer.getState().isPlaying).toBe(true);

    current!.paused = true;
    current!.ended = false;
    current!.dispatch("pause");
    expect(usePlayer.getState().isPlaying).toBe(false);
    engine.stop();
  });

  it("resumes the store when the current element starts playing", () => {
    const { audios, engine } = setupEngine();
    const [current, preload] = audios;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    usePlayer.getState().pause();
    expect(usePlayer.getState().isPlaying).toBe(false);

    preload!.paused = false;
    preload!.dispatch("playing");
    expect(usePlayer.getState().isPlaying).toBe(false);

    current!.paused = false;
    current!.dispatch("playing");
    expect(usePlayer.getState().isPlaying).toBe(true);
    engine.stop();
  });

  it("restarts playback when ended lands on the same track twice in the queue", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(1)], 0, ctx);
    current.currentTime = 180;
    current.ended = true;
    current.dispatch("ended");
    expect(usePlayer.getState().index).toBe(1);
    expect(usePlayer.getState().positionMs).toBe(0);
    expect(current.currentTime).toBe(0);
    expect(current.playCalls).toBe(2);
    expect(current.paused).toBe(false);
    engine.stop();
  });

  it("restarts playback with repeat all and a single track", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    usePlayer.setState({ repeat: "all" });
    current.currentTime = 180;
    current.ended = true;
    current.dispatch("ended");
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().positionMs).toBe(0);
    expect(current.currentTime).toBe(0);
    expect(current.playCalls).toBe(2);
    expect(current.paused).toBe(false);
    engine.stop();
  });
  it("waits for the server without skipping and resumes at the same position", async () => {
    let online = false;
    mockFetch({
      "GET /api/health": () => new Response(null, { status: online ? 200 : 502 }),
    });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2), track(3)], 0, ctx);
    usePlayer.setState({ positionMs: 42000 });
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().waitingForNetwork).toBe(true));
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().isPlaying).toBe(true);
    expect(usePlayer.getState().positionMs).toBe(42000);
    expect(useConnection.getState().online).toBe(false);
    expect(current.srcHistory).toHaveLength(1);

    online = true;
    await checkConnection();
    expect(useConnection.getState().online).toBe(true);
    expect(usePlayer.getState().waitingForNetwork).toBe(false);
    expect(current.src.endsWith("/api/tracks/1/stream?v=vid00000001")).toBe(true);
    expect(current.srcHistory).toHaveLength(2);
    expect(current.playCalls).toBe(2);

    current.currentTime = 0;
    current.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(42000);
    current.dispatch("loadedmetadata");
    expect(current.currentTime).toBe(42);
    engine.stop();
  });

  it("does not change the track while waiting with repeat all", async () => {
    let online = false;
    mockFetch({
      "GET /api/health": () => new Response(null, { status: online ? 200 : 502 }),
    });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    usePlayer.setState({ repeat: "all", positionMs: 42000 });
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().waitingForNetwork).toBe(true));
    expect(usePlayer.getState().index).toBe(0);

    online = true;
    await checkConnection();
    expect(usePlayer.getState().index).toBe(0);
    expect(current.src.endsWith("/api/tracks/1/stream?v=vid00000001")).toBe(true);
    expect(current.srcHistory).toHaveLength(2);
    expect(current.playCalls).toBe(2);
    engine.stop();
  });

  it("stops after three broken tracks in a row", async () => {
    mockFetch({ "GET /api/health": () => ({ status: "ok" }) });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext(
      [track(1), track(2), track(3), track(4), track(5)],
      0,
      ctx,
    );
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(1));
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(2));
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().isPlaying).toBe(false));
    expect(usePlayer.getState().index).toBe(2);
    engine.stop();
  });

  it("resets the broken-track count after playback progress", async () => {
    mockFetch({ "GET /api/health": () => ({ status: "ok" }) });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext(
      [track(1), track(2), track(3), track(4), track(5)],
      0,
      ctx,
    );
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(1));

    current.currentTime = 5;
    current.dispatch("timeupdate");
    expect(usePlayer.getState().positionMs).toBe(5000);

    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(2));
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().index).toBe(3));
    expect(usePlayer.getState().isPlaying).toBe(true);
    engine.stop();
  });

  it("does not skip on error while paused and reloads on the next play", () => {
    mockFetch({ "GET /api/health": () => ({ status: "ok" }) });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    usePlayer.getState().pause();
    expect(current.srcHistory).toHaveLength(1);

    current.dispatch("error");
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().isPlaying).toBe(false);
    expect(current.srcHistory).toHaveLength(1);

    usePlayer.getState().play();
    expect(usePlayer.getState().index).toBe(0);
    expect(current.srcHistory).toHaveLength(2);
    expect(current.playCalls).toBe(2);
    engine.stop();
  });

  it("clears waitingForNetwork when next is pressed while waiting", async () => {
    mockFetch({ "GET /api/health": () => new Response(null, { status: 502 }) });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    current.dispatch("error");
    await waitFor(() => expect(usePlayer.getState().waitingForNetwork).toBe(true));

    usePlayer.getState().next();
    expect(usePlayer.getState().waitingForNetwork).toBe(false);
    expect(usePlayer.getState().index).toBe(1);
    expect(current.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    engine.stop();
  });

  it("probes the connection on a waiting event", async () => {
    let probes = 0;
    mockFetch({
      "GET /api/health": () => {
        probes += 1;
        return { status: "ok" };
      },
    });
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1)], 0, ctx);
    current.dispatch("waiting");
    await waitFor(() => expect(probes).toBe(1));
    engine.stop();
  });

  it("does not assign a new src when the current track source changes", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    const position = usePlayer.getState().positionMs;
    current.srcHistory.length = 0;

    usePlayer.getState().updateSource(2, "newid000001");
    usePlayer.getState().updateSource(1, "newid000001");

    expect(usePlayer.getState().queue.map((item) => item.youtube_id)).toEqual([
      "newid000001",
      "newid000001",
    ]);
    expect(usePlayer.getState().index).toBe(0);
    expect(usePlayer.getState().positionMs).toBe(position);
    expect(current.srcHistory).toHaveLength(0);
    engine.stop();
  });

  it("plays the new source after next when the queued track source changed", () => {
    const { audios, engine } = setupEngine();
    const current = audios[0]!;
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    usePlayer.getState().updateSource(2, "newid000001");
    current.srcHistory.length = 0;

    usePlayer.getState().next();
    expect(usePlayer.getState().index).toBe(1);
    expect(current.src.endsWith("/api/tracks/2/stream?v=newid000001")).toBe(true);
    expect(current.srcHistory).toHaveLength(1);
    engine.stop();
  });
});

describe("AudioEngine with the loaded track", () => {
  it("starts it from the beginning when it is played again", () => {
    const { audios, engine } = setupEngine();
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    audios[0]!.currentTime = 25;
    usePlayer.getState().setPosition(25000);
    usePlayer.getState().playContext([track(1)], 0, ctx);
    expect(audios[0]!.currentTime).toBe(0);
    engine.stop();
  });
});

describe("AudioEngine while another device plays", () => {
  function playing(): ReturnType<typeof setupEngine> {
    const setup = setupEngine();
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    return setup;
  }

  it("falls silent and ignores its element", () => {
    const { audios, engine } = playing();
    const audio = audios[0]!;
    usePlayer.setState({ role: "remote" });
    expect(audio.paused).toBe(true);
    audio.dispatch("pause");
    expect(usePlayer.getState().isPlaying).toBe(true);
    usePlayer.setState({ positionMs: 50000 });
    audio.currentTime = 3;
    audio.dispatch("timeupdate");
    audio.dispatch("ended");
    expect(usePlayer.getState().positionMs).toBe(50000);
    expect(usePlayer.getState().index).toBe(0);
    engine.stop();
  });

  it("loads and plays nothing when tracks change or play is pressed", () => {
    const { audios, engine } = playing();
    const audio = audios[0]!;
    usePlayer.setState({ role: "remote" });
    const plays = audio.playCalls;
    audio.srcHistory.length = 0;
    usePlayer.getState().next();
    usePlayer.getState().pause();
    usePlayer.getState().play();
    usePlayer.getState().seek(10000);
    expect(audio.srcHistory).toEqual([]);
    expect(audio.playCalls).toBe(plays);
    expect(usePlayer.getState().seekRequest).toBeNull();
    engine.stop();
  });

  it("continues at the position when the music comes here", () => {
    const { audios, engine } = playing();
    const audio = audios[0]!;
    usePlayer.setState({ role: "remote", index: 1, positionMs: 60000 });
    usePlayer.setState({ role: "local", seekRequest: 60000 });
    expect(audio.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    expect(audio.currentTime).toBe(60);
    expect(audio.paused).toBe(false);
    engine.stop();
  });

  it("asks for a tap when the browser refuses to start", async () => {
    const { audios, engine } = setupEngine();
    audios[0]!.playResult = () => Promise.reject(new DOMException("no", "NotAllowedError"));
    usePlayer.getState().playContext([track(1)], 0, ctx);
    await waitFor(() => expect(usePlayer.getState().isPlaying).toBe(false));
    expect(usePlayer.getState().notice?.code).toBe("play_blocked");
    engine.stop();
  });
});

describe("AudioEngine with crossfade", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    useCrossfade.getState().setSeconds(10);
  });
  afterEach(() => vi.useRealTimers());

  /** Track 1 of `queue` plays and has `leftS` seconds left. */
  function nearEnd(leftS: number, queue = [track(1), track(2), track(3)]) {
    const setup = setupEngine({ singleElement: false });
    const [first, second] = setup.audios as [FakeAudio, FakeAudio];
    usePlayer.getState().playContext(queue, 0, ctx);
    first.duration = 180;
    second.duration = 200;
    first.currentTime = 180 - leftS;
    first.dispatch("timeupdate");
    return { ...setup, first, second };
  }

  it("shows and starts the next track while the old one fades out", () => {
    const { engine, first, second } = nearEnd(20);
    expect(second.src.endsWith("/api/tracks/2/stream?v=vid00000002")).toBe(true);
    expect(usePlayer.getState().index).toBe(0);

    usePlayer.getState().setVolume(0.5);
    first.currentTime = 170;
    first.dispatch("timeupdate");
    expect(usePlayer.getState()).toMatchObject({ index: 1, positionMs: 0, durationMs: 200_000, isPlaying: true });
    expect(second.playCalls).toBe(1);
    expect(second.volume).toBeCloseTo(0);
    expect(first.paused).toBe(false);
    expect(first.volume).toBeCloseTo(0.5);

    vi.advanceTimersByTime(5000);
    expect(first.volume).toBeCloseTo(0.5 * Math.SQRT1_2, 2);
    expect(second.volume).toBeCloseTo(0.5 * Math.SQRT1_2, 2);

    first.dispatch("ended");
    vi.advanceTimersByTime(5100);
    expect(usePlayer.getState().index).toBe(1);
    expect(first.paused).toBe(true);
    expect(second.volume).toBe(0.5);
    engine.stop();
  });

  it("keeps the normalization of both tracks", () => {
    useNormalization.getState().setEnabled(true);
    const { engine, first, second } = nearEnd(10, [track(1, { gain_db: -6 }), track(2)]);
    first.dispatch("timeupdate");
    vi.advanceTimersByTime(5000);
    expect(first.volume).toBeCloseTo(0.501 * Math.SQRT1_2, 2);
    expect(second.volume).toBeCloseTo(Math.SQRT1_2, 2);
    engine.stop();
  });

  it("waits until the next track is loaded and then fades over what is left", () => {
    const { engine, first, second } = nearEnd(20);
    second.readyState = 1;
    first.currentTime = 171;
    first.dispatch("timeupdate");
    expect(usePlayer.getState().index).toBe(0);
    second.readyState = 4;
    first.currentTime = 176;
    first.dispatch("timeupdate");
    expect(usePlayer.getState().index).toBe(1);
    vi.advanceTimersByTime(2000);
    expect(second.volume).toBeCloseTo(Math.SQRT1_2, 2);
    engine.stop();
  });

  it("ends the fade on pause and goes on with the new track alone", () => {
    const { engine, first, second } = nearEnd(10);
    vi.advanceTimersByTime(1000);
    usePlayer.getState().pause();
    expect(first.paused).toBe(true);
    expect(second.paused).toBe(true);
    usePlayer.getState().play();
    expect(first.paused).toBe(true);
    expect(second.paused).toBe(false);
    expect(second.volume).toBe(1);
    engine.stop();
  });

  it("a skip during the fade silences the old track", () => {
    const { engine, first, second } = nearEnd(10);
    usePlayer.getState().next();
    expect(usePlayer.getState().index).toBe(2);
    expect(first.paused).toBe(true);
    expect(second.src.endsWith("/api/tracks/3/stream?v=vid00000003")).toBe(true);
    expect(second.volume).toBe(1);
    engine.stop();
  });

  it("back during the fade starts the old track again", () => {
    const { engine, first, second } = nearEnd(10);
    usePlayer.getState().previous();
    expect(usePlayer.getState().index).toBe(0);
    expect(first).toMatchObject({ paused: false, currentTime: 0, volume: 1 });
    expect(second.paused).toBe(true);
    engine.stop();
  });

  it("falls silent completely when another device takes the music", () => {
    const { engine, first, second } = nearEnd(10);
    usePlayer.setState({ role: "remote" });
    expect(first.paused).toBe(true);
    expect(second.paused).toBe(true);
    engine.stop();
  });

  it("does not fade with repeat one, after the last track, on a button press, or on iOS", () => {
    const repeat = nearEnd(20);
    usePlayer.setState({ repeat: "one" });
    repeat.first.currentTime = 175;
    repeat.first.dispatch("timeupdate");
    expect(usePlayer.getState().index).toBe(0);
    usePlayer.setState({ repeat: "off" });
    usePlayer.getState().next();
    expect(repeat.first.paused).toBe(true);
    expect(repeat.second.volume).toBe(1);
    repeat.engine.stop();

    const last = nearEnd(5, [track(1)]);
    expect(usePlayer.getState()).toMatchObject({ index: 0, isPlaying: true });
    last.engine.stop();

    const ios = setupEngine({ singleElement: true });
    usePlayer.getState().playContext([track(1), track(2)], 0, ctx);
    Object.assign(ios.audios[0]!, { duration: 180, currentTime: 175 });
    ios.audios[0]!.dispatch("timeupdate");
    expect(usePlayer.getState().index).toBe(0);
    ios.engine.stop();
  });
});

describe("AudioEngine without gaps", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "performance"] });
  });
  afterEach(() => vi.useRealTimers());

  /** Track 1 plays and has `leftS` seconds left. */
  function nearEnd(leftS: number, options = { singleElement: false }) {
    const setup = setupEngine(options);
    const [first, second] = setup.audios as [FakeAudio, FakeAudio];
    usePlayer.getState().playContext([track(1), track(2, { gain_db: -6 }), track(3)], 0, ctx);
    first.duration = 180;
    first.currentTime = 170;
    first.dispatch("timeupdate");
    first.currentTime = 180 - leftS;
    first.dispatch("timeupdate");
    return { ...setup, first, second };
  }

  function pass(audio: FakeAudio, ms: number) {
    audio.currentTime += ms / 1000;
    vi.advanceTimersByTime(ms);
  }

  it("starts the next track just before the end, and both sound with their full volume", () => {
    const { first, second } = nearEnd(0.5);
    pass(first, 400);
    expect(second.playCalls).toBe(0);
    pass(first, 30);
    expect([second.playCalls, first.paused, first.volume, second.volume]).toEqual([1, false, 1, 1]);
    expect(usePlayer.getState()).toMatchObject({ index: 1, isPlaying: true });
    // The end of the old track changes nothing any more.
    first.dispatch("ended");
    expect(usePlayer.getState().index).toBe(1);
    vi.advanceTimersByTime(1000);
    expect(first.paused).toBe(true);
  });

  it("learns how long a start takes", () => {
    const { first, second } = nearEnd(0.5);
    pass(first, 470);
    second.duration = 200;
    // Half a second after `play()` only 380 ms were heard: the next start comes 80 ms before the end.
    second.currentTime = 0.38;
    vi.advanceTimersByTime(600);
    second.currentTime = 170;
    second.dispatch("timeupdate");
    second.currentTime = 199.5;
    second.dispatch("timeupdate");
    pass(second, 430);
    expect(usePlayer.getState().index).toBe(2);
  });

  it("does nothing early after a pause or a seek, or when the track is not loaded", () => {
    const paused = nearEnd(0.5);
    usePlayer.getState().pause();
    vi.advanceTimersByTime(1000);
    expect(usePlayer.getState().index).toBe(0);
    paused.engine.stop();

    const moved = nearEnd(0.5);
    usePlayer.getState().seek(60_000);
    vi.advanceTimersByTime(1000);
    expect(usePlayer.getState().index).toBe(0);
    moved.engine.stop();

    const loading = nearEnd(0.5);
    loading.second.readyState = 1;
    pass(loading.first, 490);
    expect(usePlayer.getState().index).toBe(0);
    loading.first.ended = true;
    loading.first.dispatch("ended");
    expect(usePlayer.getState().index).toBe(1);
  });

  it("waits for the end with repeat one and on iOS", () => {
    const { first, engine } = nearEnd(5);
    usePlayer.setState({ repeat: "one" });
    first.currentTime = 179.5;
    first.dispatch("timeupdate");
    pass(first, 490);
    expect(first.playCalls).toBe(1);
    engine.stop();

    const ios = nearEnd(0.5, { singleElement: true });
    pass(ios.first, 490);
    expect(usePlayer.getState().index).toBe(0);
  });
});
