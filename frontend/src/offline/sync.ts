/** Offline download sync and lifecycle. */
import { useEffect, useRef } from "react";
import { ApiError, api } from "../lib/api";
import { checkConnection, useConnection } from "../lib/connection";
import type { AlbumDetail, Playlist, PlaylistDetail, Track } from "../lib/types";
import {
  clearFiles,
  offlineSupported,
  readState,
  saveCovers,
  savePlaylistCover,
  saveTrack,
  writeState,
  type OfflineSource,
  type OfflineState,
} from "./files";
import { coverId } from "../tracks/coverId";
import { folderNames, useSongFormat } from "./format";
import { downloadPaths } from "./names";
import { accessTo, currentPlace, plainPath, readPlaces, storedIds, workerKnowsNames } from "./places";
import { Shelf } from "./shelf";
import {
  setOfflineLoading,
  useOffline,
  wantedTracks,
  type OfflineStatus,
} from "./store";

const LOCK_NAME = "bs-offline-sync";
/** As the server allows for `ids`. */
const MAX_IDS = 1000;
/** An import changes the library with every song. */
const LIBRARY_DELAY_MS = 30_000;

let activeRun: Promise<void> | null = null;
let rerunRequested = false;
let waiters: (() => void)[] = [];
let download: AbortController | null = null;
let libraryTimer: ReturnType<typeof setTimeout> | null = null;

function isOfflineError(error: unknown): boolean {
  return error instanceof ApiError && (error.code === "offline" || error.status === 0);
}

function isQuotaError(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as { name?: unknown }).name === "QuotaExceededError"
  );
}

function requestPersist(): void {
  try {
    const result = navigator.storage?.persist?.();
    if (result && typeof result.catch === "function") void result.catch(() => undefined);
  } catch {
    // Persistent storage is best effort.
  }
}

async function saveStateSafe(): Promise<void> {
  try {
    const { userId, sources, bytes } = useOffline.getState();
    if (userId === null) return;
    const state: OfflineState = { version: 1, user_id: userId, sources, bytes };
    await writeState(state);
  } catch {
    // A failed state write must not abort the sync; the cache is the source of truth.
  }
}

/** Where the songs lie, and whether they can be reached there. */
async function readPlace(): Promise<void> {
  const place = await currentPlace();
  const folder = place && `${place.parent.name}/${place.folder.name}`;
  useOffline.setState({ folder, access: await accessTo(place) });
}

/** The user chose another place, or gave access to it. */
export async function placeChanged(): Promise<void> {
  await readPlace();
  useOffline.setState({ available: await storedIds() });
  await syncOffline();
}

async function runLoadOffline(userId: number): Promise<void> {
  if (!offlineSupported()) return;
  await readPlace();
  const state = await readState();
  if (state === null) {
    useOffline.setState({
      userId,
      sources: [],
      available: new Set<string>(),
      bytes: {},
      status: "idle",
    });
    return;
  }
  if (state.user_id !== userId) {
    await clearFiles();
    useOffline.setState({
      userId,
      sources: [],
      available: new Set<string>(),
      bytes: {},
      status: "idle",
    });
    return;
  }
  const available = await storedIds();
  const bytes: Record<string, number> = {};
  for (const [id, size] of Object.entries(state.bytes)) {
    if (available.has(id)) bytes[id] = size;
  }
  useOffline.setState({
    userId,
    sources: state.sources,
    available,
    bytes,
    status: "idle",
  });
}

export function loadOffline(userId: number): Promise<void> {
  if (!offlineSupported()) return Promise.resolve();
  const promise = runLoadOffline(userId);
  setOfflineLoading(promise);
  return promise;
}

function updateSource(key: string, update: Partial<Omit<OfflineSource, "key" | "type" | "id">>): void {
  const sources = useOffline
    .getState()
    .sources.map((source) => (source.key === key ? { ...source, ...update } : source));
  useOffline.setState({ sources });
}

function removeSource(key: string): void {
  const sources = useOffline.getState().sources.filter((source) => source.key !== key);
  useOffline.setState({ sources });
}

/** The files the user wants in the current place, by path. */
function wantedFiles(shelf: Shelf): Map<string, Track> {
  const { sources } = useOffline.getState();
  if (!shelf.isPlain) return downloadPaths(sources, useSongFormat.getState().format, folderNames());
  return new Map([...wantedTracks(sources)].map(([id, track]) => [plainPath(id), track]));
}

/** Shows what is here now. */
function report(shelf: Shelf): void {
  const known = useOffline.getState().bytes;
  const stored = shelf.stored();
  const bytes = Object.fromEntries([...stored].map(([id, size]) => [id, size ?? known[id] ?? 0]));
  useOffline.setState({ available: new Set(stored.keys()), bytes, missing: shelf.missing().length });
}

function want(shelf: Shelf): Map<string, Track> {
  const wanted = wantedFiles(shelf);
  shelf.want(new Map([...wanted].map(([path, track]) => [path, track.youtube_id])));
  return wanted;
}

/** Copies, renames and deletes. Needs no network, so it also runs in the offline mode. False when there is no room for it. */
async function tidy(shelf: Shelf): Promise<boolean> {
  want(shelf);
  try {
    await shelf.settle();
  } catch (error) {
    if (isQuotaError(error)) return false;
    // The rest is still where it was; the next sync goes on.
  } finally {
    report(shelf);
  }
  return true;
}

async function downloadMissing(shelf: Shelf): Promise<OfflineStatus | null> {
  const failed = new Set<string>();
  let saved = 0;
  let { sources } = useOffline.getState();
  let wanted = want(shelf);
  while (true) {
    if (useOffline.getState().sources !== sources) {
      ({ sources } = useOffline.getState());
      wanted = want(shelf);
    }
    const next = shelf.missing().find(([, id]) => !failed.has(id));
    const track = next && wanted.get(next[0]);
    if (!next || !track) break;
    try {
      download = new AbortController();
      const size = await saveTrack(shelf, next[0], track, download.signal);
      if (shelf.isPlain) {
        useOffline.setState(({ bytes }) => ({ bytes: { ...bytes, [track.youtube_id]: size } }));
      }
      report(shelf);
      saved += 1;
      if (saved % 10 === 0) await saveStateSafe();
    } catch (error) {
      report(shelf);
      if (isQuotaError(error)) return "full";
      if (error instanceof ApiError) {
        failed.add(track.youtube_id);
        continue;
      }
      await readPlace();
      if (useOffline.getState().access !== "ok") return "paused";
      const online = await checkConnection();
      if (!online) return "paused";
      failed.add(track.youtube_id);
    }
  }
  return null;
}

/** Songs that are here and got another cover since. */
async function saveNewCovers(before: Map<string, Track>): Promise<void> {
  const { sources, available } = useOffline.getState();
  for (const [id, track] of wantedTracks(sources)) {
    const old = before.get(id);
    if (old && available.has(id) && coverId(old) !== coverId(track)) await saveCovers(track);
  }
}

/** Ask the server what a source contains now. */
async function refreshSource(source: OfflineSource): Promise<void> {
  if (source.type === "playlist") {
    const { entries, ...playlist } = await api.getFresh<PlaylistDetail>(`/api/playlists/${source.id}`);
    updateSource(source.key, { name: playlist.name, tracks: entries.map((entry) => entry.track), playlist });
    await savePlaylistCover(playlist);
  } else if (source.type === "album") {
    const { tracks, duration_s: _, ...album } = await api.getFresh<AlbumDetail>(`/api/albums/${source.id}`);
    updateSource(source.key, { name: album.title, tracks, album });
  } else if (source.type === "liked") {
    updateSource(source.key, { tracks: await api.getFresh<Track[]>("/api/likes") });
  }
}

/** All single songs with one request. */
async function refreshSingles(sources: OfflineSource[]): Promise<void> {
  for (let start = 0; start < sources.length; start += MAX_IDS) {
    const part = sources.slice(start, start + MAX_IDS);
    const page = await api.getFresh<{ items: Track[] }>(`/api/tracks?ids=${part.map(({ id }) => id).join(",")}`);
    const tracks = new Map(page.items.map((track) => [track.id, track]));
    for (const { key, id } of part) {
      const track = tracks.get(id ?? -1);
      // Deleted, or somebody made it private.
      if (track === undefined) removeSource(key);
      else updateSource(key, { name: track.title, tracks: [track] });
    }
  }
}

/** The files on this device, null when their folder cannot be reached. */
async function openShelf(): Promise<Shelf | null> {
  let shelf: Shelf | null;
  try {
    shelf = await Shelf.open();
  } catch {
    // The drive was removed just now.
    shelf = null;
  }
  if (shelf === null) return null;
  const { broken } = useOffline.getState();
  if (broken.size > 0) {
    for (const id of broken) await shelf.forget(id);
    useOffline.setState({ broken: new Set() });
  }
  return shelf;
}

async function runOnce(): Promise<void> {
  if (useOffline.getState().userId === null) return;
  await readPlace();
  const shelf = await openShelf();
  if (shelf !== null && !shelf.isPlain && !(await workerKnowsNames())) {
    // `useOfflineSync` goes on when the new one is there.
    useOffline.setState({ available: new Set(shelf.stored().keys()) });
    return;
  }
  if (shelf === null) {
    // What lies in an earlier place still plays.
    useOffline.setState({ available: await storedIds() });
  } else {
    if ((await readPlaces()).length > 1) useOffline.setState({ status: "moving" });
    if (!(await tidy(shelf))) {
      useOffline.setState({ status: "full" });
      return;
    }
  }
  if (useConnection.getState().offlineMode) {
    useOffline.setState({ status: useOffline.getState().missing > 0 ? "paused" : "idle" });
    return;
  }
  useOffline.setState({ status: "syncing" });
  let stopped: OfflineStatus | null = null;
  try {
    const { sources } = useOffline.getState();
    const before = wantedTracks(sources);
    const singles = sources.filter((source) => source.type === "track");
    const lists = sources.filter((source) => source.type !== "track");
    const refreshes = lists.map((source) => ({ key: source.key, run: () => refreshSource(source) }));
    if (singles.length > 0) refreshes.push({ key: "", run: () => refreshSingles(singles) });
    for (const { key, run } of refreshes) {
      if (key !== "" && !useOffline.getState().sources.some((source) => source.key === key)) continue;
      try {
        await run();
      } catch (error) {
        if (error instanceof ApiError && (error.status === 403 || error.status === 404)) {
          removeSource(key);
          continue;
        }
        if (isOfflineError(error)) {
          stopped = "paused";
          break;
        }
        // Other errors keep the old tracks.
      }
    }
    if (stopped === null) {
      try {
        await api.getFresh<Playlist[]>("/api/playlists?scope=library");
      } catch {
        // Only warms the service worker cache.
      }
      const settled = shelf === null || (await tidy(shelf));
      await saveNewCovers(before);
      stopped = shelf === null ? "paused" : settled ? await downloadMissing(shelf) : "full";
      await shelf?.leaveEmpty();
    }
    await saveStateSafe();
  } finally {
    useOffline.setState({ status: stopped ?? "idle" });
  }
}

async function runWithLock(): Promise<void> {
  if (useOffline.getState().userId === null) return;
  const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
  if (locks && typeof locks.request === "function") {
    await locks.request(LOCK_NAME, { ifAvailable: true }, async (lock) => {
      if (!lock) return;
      await runOnce();
    });
  } else {
    await runOnce();
  }
}

export function syncOffline(): Promise<void> {
  if (!offlineSupported()) return Promise.resolve();
  if (useOffline.getState().userId === null) return Promise.resolve();
  if (activeRun) {
    rerunRequested = true;
    return new Promise<void>((resolve) => {
      waiters.push(resolve);
    });
  }
  const run = (async () => {
    try {
      do {
        rerunRequested = false;
        await runWithLock();
      } while (rerunRequested);
    } finally {
      activeRun = null;
      const pending = waiters;
      waiters = [];
      for (const resolve of pending) resolve();
    }
  })();
  activeRun = run;
  return run;
}

/** Songs were edited, replaced or deleted, or an album got another one. */
export function syncAfterLibraryChange(): void {
  if (libraryTimer !== null || useOffline.getState().sources.length === 0) return;
  libraryTimer = setTimeout(() => {
    libraryTimer = null;
    void syncOffline();
  }, LIBRARY_DELAY_MS);
}

/** The offline mode is on: no byte more. The next sync begins the current song again. */
export function stopDownloads(): void {
  download?.abort();
}

export async function enableSource(source: OfflineSource): Promise<void> {
  if (!offlineSupported()) return;
  const current = useOffline.getState();
  const exists = current.sources.some((candidate) => candidate.key === source.key);
  const sources = exists
    ? current.sources.map((candidate) => (candidate.key === source.key ? source : candidate))
    : [...current.sources, source];
  useOffline.setState({ sources });
  await saveStateSafe();
  requestPersist();
  await syncOffline();
}

export async function disableSource(key: string): Promise<void> {
  if (!offlineSupported()) return;
  const sources = useOffline.getState().sources.filter((source) => source.key !== key);
  useOffline.setState({ sources });
  await saveStateSafe();
  await syncOffline();
}

export async function clearOffline(): Promise<void> {
  if (!offlineSupported()) return;
  await clearFiles();
  useOffline.setState({
    sources: [],
    available: new Set<string>(),
    bytes: {},
    status: "idle",
  });
}

export function useOfflineSync(userId: number | null): void {
  const online = useConnection((state) => state.online);
  const wasOnline = useRef(online);

  useEffect(() => {
    if (userId === null) return;
    let cancelled = false;
    void (async () => {
      await loadOffline(userId);
      if (!cancelled) void syncOffline();
    })();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  useEffect(() => {
    if (userId === null) return;
    const goOn = () => void syncOffline();
    navigator.serviceWorker?.addEventListener?.("controllerchange", goOn);
    return () => navigator.serviceWorker?.removeEventListener?.("controllerchange", goOn);
  }, [userId]);

  useEffect(() => {
    if (!wasOnline.current && online && userId !== null) void syncOffline();
    wasOnline.current = online;
  }, [online, userId]);

  useEffect(() => {
    function onVisibilityChange(): void {
      if (document.visibilityState === "visible" && userId !== null) void syncOffline();
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [userId]);
}
