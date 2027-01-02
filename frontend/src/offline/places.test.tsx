import { act, cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { downloadFolder } from "../../pwaCaching";
import type { DesktopShell } from "../desktop/shell";
import { useLocale } from "../i18n";
import { useConnection } from "../lib/connection";
import { installFakeCaches, type FakeCaches } from "../test/fakeCaches";
import { FakeFolder, installFakeFolders } from "../test/fakeFolders";
import { renderWithProviders } from "../test/render";
import { DownloadPlace, FolderAccessBanner } from "./DownloadPlace";
import type { OfflineSource } from "./files";
import { chooseSongFormat } from "./format";
import { AUDIO_CACHE, chooseBrowserStorage, chooseFolder, offlineAudioUrl, storedIds } from "./places";
import { useOffline } from "./store";
import { clearOffline, disableSource, enableSource, loadOffline, placeChanged, syncOffline } from "./sync";

let caches: FakeCaches;
let folders: ReturnType<typeof installFakeFolders>;
let music: FakeFolder;
/** What the server was asked for: the id of the track, with the ending for a file with tags. */
let streams: string[];
let playlists: Record<number, unknown>;

function source(id: number): OfflineSource {
  const track = {
    id,
    youtube_id: `vid${id}`,
    title: `Song ${id}`,
    artist: { id: 1, name: "Band" },
    status: "ready",
    has_cover: false,
    source_audio: { flac: id === 2 },
  };
  return { key: `track:${id}`, type: "track", id, name: `Song ${id}`, tracks: [track] } as unknown as OfflineSource;
}

function playlist(id: number, name: string, songs: number[]): OfflineSource {
  playlists[id] = { id, name, entries: songs.map((song) => ({ track: source(song).tracks[0] })) };
  return { key: `playlist:${id}`, type: "playlist", id, name, tracks: songs.flatMap((song) => source(song).tracks) };
}

/** Of a song that was loaded on its own. */
const single = (id: number, ending = "m4a"): string => `Single tracks/Band - Song ${id}.${ending}`;

function answerRequest(input: RequestInfo | URL): Response {
  const url = new URL(String(input), "http://localhost/");
  const stream = /^\/api\/tracks\/(\d+)\/(?:stream|file(\.\w+))/.exec(url.pathname);
  if (stream) {
    streams.push(stream[1]! + (stream[2] ?? ""));
    return new Response(`song ${stream[1]}`, { headers: { "Content-Length": "6" } });
  }
  const list = /^\/api\/playlists\/(\d+)$/.exec(url.pathname);
  if (list) return new Response(JSON.stringify(playlists[Number(list[1])]), { headers: { "Content-Type": "application/json" } });
  const ids = url.searchParams.get("ids");
  const items = ids?.split(",").flatMap((id) => source(Number(id)).tracks);
  return new Response(JSON.stringify(ids ? { items } : []), { headers: { "Content-Type": "application/json" } });
}

async function cached(): Promise<string[]> {
  return (await (await caches.open(AUDIO_CACHE)).keys()).map(({ url }) => url.split("/").pop()!);
}

function throughWorker(id: string, range?: string): Promise<Response | undefined> {
  const request = new Request(new URL(id === "names" ? "/offline/audio/names" : offlineAudioUrl(id), "http://localhost/"), { headers: range ? { range } : {} });
  return downloadFolder.cachedResponseWillBeUsed({ request });
}

beforeEach(async () => {
  useLocale.setState({ locale: "en" });
  useConnection.setState({ online: true, offlineMode: false });
  caches = installFakeCaches();
  folders = installFakeFolders();
  music = new FakeFolder("Music");
  folders.pick(music);
  streams = [];
  playlists = {};
  chooseSongFormat("aac");
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => answerRequest(input)));
  await loadOffline(1);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
  delete window.homejamDesktop;
  useOffline.setState({ userId: null, sources: [], available: new Set(), bytes: {}, status: "idle", folder: null, access: "ok", missing: 0, broken: new Set() });
});

describe("a folder for the downloads", () => {
  it("gets what is there again with names and tags, and gives it back", async () => {
    await enableSource(source(1));
    expect(await cached()).toEqual(["vid1.m4a"]);

    expect(await chooseFolder()).toBe(true);
    await placeChanged();
    expect(music.list("Homejam")).toEqual([single(1)]);
    expect(await caches.has(AUDIO_CACHE)).toBe(false);
    expect(useOffline.getState()).toMatchObject({ folder: "Music/Homejam", access: "ok", status: "idle", missing: 0 });

    await enableSource(source(2));
    expect(music.list("Homejam")).toEqual([single(1), single(2)]);
    await disableSource("track:1");
    expect(music.list("Homejam")).toEqual([single(2)]);

    await chooseBrowserStorage();
    await placeChanged();
    expect(await cached()).toEqual(["vid2.m4a"]);
    expect(music.children.size).toBe(0);
    expect(useOffline.getState().folder).toBeNull();
    expect(streams).toEqual(["1", "1.m4a", "2.m4a"]);
  });

  it("has a folder for each playlist, and loads a song once", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(playlist(1, "Party", [1, 2]));
    await enableSource(playlist(2, "Chill", [1]));
    expect(music.list("Homejam")).toEqual(["Chill/Band - Song 1.m4a", "Party/Band - Song 1.m4a", "Party/Band - Song 2.m4a"]);
    expect(useOffline.getState().bytes).toEqual({ vid1: 12, vid2: 6 });

    // Another name, one song less.
    playlist(1, "Party 2026", [1]);
    await syncOffline();
    expect(music.list("Homejam")).toEqual(["Chill/Band - Song 1.m4a", "Party 2026/Band - Song 1.m4a"]);
    await disableSource("playlist:1");
    expect(music.list("Homejam")).toEqual(["Chill/Band - Song 1.m4a"]);
    expect(await (music.children.get("Homejam") as FakeFolder).keys().next()).toMatchObject({ value: "Chill" });
    expect(streams).toEqual(["1.m4a", "2.m4a"]);
  });

  it("takes files to another folder without loading them again", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(playlist(1, "Party", [1, 2]));
    const stick = new FakeFolder("Stick");
    folders.pick(stick);
    useConnection.setState({ online: false, offlineMode: true });
    await chooseFolder();
    await placeChanged();
    expect(stick.list("Homejam")).toEqual(["Party/Band - Song 1.m4a", "Party/Band - Song 2.m4a"]);
    expect(music.children.size).toBe(0);
    expect(streams).toHaveLength(2);
  });

  it("replaces every file when the format changes, and plays the old one until then", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(playlist(1, "Party", [1, 2]));
    chooseSongFormat("best");
    useConnection.setState({ online: false, offlineMode: true });
    await syncOffline();
    expect(useOffline.getState()).toMatchObject({ status: "paused", missing: 1, available: new Set(["vid1", "vid2"]) });
    expect((await throughWorker("vid2"))?.headers.get("Content-Type")).toBe("audio/mp4");

    useConnection.setState({ online: true, offlineMode: false });
    await syncOffline();
    expect(music.list("Homejam")).toEqual(["Party/Band - Song 1.m4a", "Party/Band - Song 2.flac"]);
    expect((await throughWorker("vid2"))?.headers.get("Content-Type")).toBe("audio/flac");
    expect(streams).toEqual(["1.m4a", "2.m4a", "2.flac"]);

    chooseSongFormat("mp3");
    await syncOffline();
    expect(music.list("Homejam")).toEqual(["Party/Band - Song 1.mp3", "Party/Band - Song 2.mp3"]);
  });

  it("gives the files from before they had names new ones", async () => {
    await chooseFolder();
    await placeChanged();
    const own = await music.getDirectoryHandle("Homejam");
    for (const id of ["vid1", "vid7"]) {
      const file = await own.getFileHandle(`${id}.m4a`, { create: true });
      await new Response("old").body!.pipeTo(await file.createWritable());
    }
    expect((await throughWorker("vid1"))?.status).toBe(200);
    await enableSource(source(1));
    expect(music.list("Homejam")).toEqual([single(1)]);
  });

  it("leaves the old names while the service worker of the old version runs", async () => {
    await chooseFolder();
    await placeChanged();
    const file = await (await music.getDirectoryHandle("Homejam")).getFileHandle("vid1.m4a", { create: true });
    await new Response("old").body!.pipeTo(await file.createWritable());
    let isNew = false;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) !== "/offline/audio/names") return answerRequest(input);
      if (!isNew) throw new TypeError("Failed to fetch");
      return (await throughWorker("names")) ?? new Response("");
    }));
    Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: { controller: {} } });
    await enableSource(source(1));
    expect(music.list("Homejam")).toEqual(["vid1.m4a"]);
    expect(useOffline.getState()).toMatchObject({ available: new Set(["vid1"]), status: "idle" });
    isNew = true;
    await syncOffline();
    expect(music.list("Homejam")).toEqual([single(1)]);
  });

  it("loads a file again that somebody deleted, or that cannot be played", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    const folder = await (await music.getDirectoryHandle("Homejam")).getDirectoryHandle("Single tracks");
    await folder.removeEntry("Band - Song 1.m4a");
    await syncOffline();
    expect(music.list("Homejam")).toEqual([single(1)]);
    useOffline.getState().markMissing("vid1");
    await syncOffline();
    expect(music.list("Homejam")).toEqual([single(1)]);
    expect(streams).toHaveLength(3);
  });

  it("never touches the files of somebody else", async () => {
    const other = await music.getDirectoryHandle("Homejam", { create: true });
    await other.getFileHandle("vid9.m4a", { create: true });
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    const own = await music.getDirectoryHandle("Homejam 2");
    await own.getFileHandle("notes.txt", { create: true });

    await clearOffline();
    expect(music.list("Homejam")).toEqual(["vid9.m4a"]);
    expect(music.list("Homejam 2")).toEqual(["notes.txt"]);
    await chooseBrowserStorage();
    await placeChanged();
    expect(music.list("Homejam 2")).toEqual(["notes.txt"]);
  });

  it("keeps everything playable when the new place is full, and goes on later", async () => {
    await enableSource(source(1));
    music.full = true;
    await chooseFolder();
    await placeChanged();
    expect(useOffline.getState().status).toBe("full");
    expect(await storedIds()).toEqual(new Set(["vid1"]));
    expect(await cached()).toEqual(["vid1.m4a"]);
    expect(music.list("Homejam")).toEqual([]);

    music.full = false;
    await syncOffline();
    expect(music.list("Homejam")).toEqual([single(1)]);
    expect(await cached()).toEqual([]);
  });

  it("goes back to the browser in the offline mode, and to a folder after it", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    useConnection.setState({ online: false, offlineMode: true });
    await chooseBrowserStorage();
    await placeChanged();
    expect(await cached()).toEqual(["vid1.m4a"]);
    // In there are no tags, so the server has to be asked.
    await chooseFolder();
    await placeChanged();
    expect(music.list("Homejam")).toEqual([]);
    expect(useOffline.getState()).toMatchObject({ status: "paused", missing: 1, available: new Set(["vid1"]) });
    useConnection.setState({ online: true, offlineMode: false });
    await syncOffline();
    expect(music.list("Homejam")).toEqual([single(1)]);
    expect(await cached()).toEqual([]);
  });

  it("waits for a drive that is gone instead of loading everything elsewhere", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    music.connected = false;
    await syncOffline();
    expect(useOffline.getState().access).toBe("gone");
    expect(useOffline.getState().available.size).toBe(0);
    await enableSource(source(2));
    await disableSource("track:1");
    expect(streams).toEqual(["1.m4a"]);

    music.connected = true;
    await syncOffline();
    expect(useOffline.getState().access).toBe("ok");
    expect(music.list("Homejam")).toEqual([single(2)]);
  });

  it("starts anew in the same folder when only its own one was deleted", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    const own = await music.getDirectoryHandle("Homejam");
    music.children.clear();
    vi.spyOn(own, "keys").mockImplementation(() => {
      throw new DOMException("deleted", "NotFoundError");
    });
    await chooseFolder();
    await placeChanged();
    expect(music.list("Homejam")).toEqual([single(1)]);
    // Picked once more, nothing happens.
    await chooseFolder();
    await placeChanged();
    expect([...music.children.keys()]).toEqual(["Homejam"]);
    expect(streams).toEqual(["1.m4a", "1.m4a"]);
  });

  it("deletes the songs of another user", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    await loadOffline(2);
    expect(music.list("Homejam")).toEqual([]);
    expect(useOffline.getState().folder).toBe("Music/Homejam");
  });
});

describe("the service worker", () => {
  beforeEach(async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
  });

  it("answers with the file, or the part a player asks for", async () => {
    const whole = await throughWorker("vid1");
    expect(whole?.status).toBe(200);
    expect(whole?.headers.get("Content-Length")).toBe("6");

    const cases = [
      ["bytes=0-", "bytes 0-5/6"],
      ["bytes=2-3", "bytes 2-3/6"],
      ["bytes=4-99", "bytes 4-5/6"],
      ["bytes=-2", "bytes 4-5/6"],
    ] as const;
    for (const [range, expected] of cases) {
      const part = await throughWorker("vid1", range);
      expect(part?.status).toBe(206);
      expect(part?.headers.get("Content-Range")).toBe(expected);
    }
    expect((await throughWorker("vid1", "bytes=6-"))?.status).toBe(416);
  });

  it("knows nothing about songs that are not there or not reachable", async () => {
    expect(await throughWorker("vid2")).toBeUndefined();
    music.permission = "prompt";
    expect(await throughWorker("vid1")).toBeUndefined();
  });

  it("prefers the cache", async () => {
    const cachedResponse = new Response("cached");
    const request = new Request("http://localhost/offline/audio/vid1.m4a");
    expect(await downloadFolder.cachedResponseWillBeUsed({ cachedResponse, request })).toBe(cachedResponse);
  });
});

describe("DownloadPlace", () => {
  it("chooses a folder and goes back to the browser", async () => {
    renderWithProviders(<DownloadPlace />);
    expect(screen.getByText("In the browser")).toBeDefined();
    fireEvent.click(screen.getByRole("button", { name: "Choose folder" }));
    expect(await screen.findByText("Music/Homejam")).toBeDefined();
    expect(screen.getByText(/A folder for each playlist and album/)).toBeDefined();
    fireEvent.change(screen.getByLabelText("File format"), { target: { value: "mp3" } });
    expect(await screen.findByText(/Runs on nearly every device/)).toBeDefined();
    expect(localStorage.getItem("bs.downloadFormat")).toBe("mp3");
    fireEvent.click(screen.getByRole("button", { name: "Use the browser" }));
    expect(await screen.findByText("In the browser")).toBeDefined();
    expect(screen.queryByLabelText("File format")).toBeNull();
  });

  it("says when a folder cannot be used", async () => {
    music.permission = "denied";
    renderWithProviders(<DownloadPlace />);
    fireEvent.click(screen.getByRole("button", { name: "Choose folder" }));
    expect(await screen.findByText("This folder cannot be used. Choose another one.")).toBeDefined();
  });

  it("explains why other browsers and old desktop apps cannot do it", () => {
    window.homejamDesktop = {} as DesktopShell;
    renderWithProviders(<DownloadPlace />);
    expect(screen.getByText("In the app")).toBeDefined();
    expect(screen.getByText("Update the desktop app to choose a folder.")).toBeDefined();
    cleanup();
    delete window.homejamDesktop;
    vi.stubGlobal("showDirectoryPicker", undefined);
    renderWithProviders(<DownloadPlace />);
    expect(screen.getByText(/This browser does not let web pages use a folder/)).toBeDefined();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("asks for the folder again after a restart of the browser", async () => {
    await chooseFolder();
    await placeChanged();
    await enableSource(source(1));
    music.permission = "prompt";
    await loadOffline(1);
    expect(useOffline.getState().available.size).toBe(0);

    renderWithProviders(<FolderAccessBanner />);
    fireEvent.click(screen.getByRole("button", { name: "Allow access" }));
    await waitFor(() => expect(useOffline.getState().available).toEqual(new Set(["vid1"])));
    expect(screen.queryByRole("status")).toBeNull();
    expect(streams).toEqual(["1.m4a"]);
    await act(async () => {});
  });
});
