/**
 * Where the downloaded songs lie: in the storage of the browser under their id, or in a folder the user chose, with names for
 * people (`names.ts`; Chromium and the desktop app). Only the songs move; covers and lists stay in Cache Storage. The first
 * place takes new songs. Earlier ones stay readable until `shelf.ts` has emptied them, so a move may stop at any time.
 */
import { desktopShell } from "../desktop/shell";

export const AUDIO_CACHE = "bs-offline-audio";
/** `pwaCaching.ts` reads this database in the service worker, with names of its own: it cannot import anything. */
const DATABASE = "bs-offline-places";
const STORE = "places";
const KEY = "list";
/** Which song a file in a folder is, by the id of the place and its path in there. */
const FILES_KEY = "files";
/** Made inside of the folder the user picks, so everything in it is ours to delete. */
const FOLDER = "Homejam";

export interface FolderPlace {
  id: string;
  /** What the user picked. */
  parent: FileSystemDirectoryHandle;
  folder: FileSystemDirectoryHandle;
}

/** Null is the storage of the browser. */
export type Place = FolderPlace | null;

/** `ask`: the browser wants a click first. `gone`: deleted, or on a drive that is not connected. */
export type PlaceAccess = "ok" | "ask" | "gone";

/** Not in the types of TypeScript, because only Chromium has it. */
interface Permissions {
  queryPermission: (options: { mode: "readwrite" }) => Promise<PermissionState>;
  requestPermission: (options: { mode: "readwrite" }) => Promise<PermissionState>;
}
type Picker = (options: { id: string; mode: "readwrite"; startIn: string }) => Promise<FileSystemDirectoryHandle>;

function picker(): Picker | undefined {
  return (globalThis as { showDirectoryPicker?: Picker }).showDirectoryPicker;
}

function permissions(handle: FileSystemDirectoryHandle): Permissions {
  return handle as unknown as Permissions;
}

/** Older desktop apps have the picker, but refuse the access. */
export function canChooseFolder(): boolean {
  const shell = desktopShell();
  return picker() !== undefined && (shell === undefined || shell.canChooseFolder === true);
}

function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function withStore<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => Promise<T>): Promise<T> {
  const opening = indexedDB.open(DATABASE, 1);
  opening.onupgradeneeded = () => opening.result.createObjectStore(STORE);
  const database = await done(opening);
  try {
    return await run(database.transaction(STORE, mode).objectStore(STORE));
  } finally {
    database.close();
  }
}

function listFrom(stored: unknown): Place[] {
  return Array.isArray(stored) && stored.length > 0 ? (stored as Place[]) : [null];
}

export async function readPlaces(): Promise<Place[]> {
  try {
    return listFrom(await withStore("readonly", (store) => done(store.get(KEY))));
  } catch {
    return [null];
  }
}

async function updatePlaces(change: (places: Place[]) => Place[]): Promise<void> {
  await withStore("readwrite", async (store) => {
    await done(store.put(change(listFrom(await done(store.get(KEY)))), KEY));
  });
}

export function samePlace(one: Place | undefined, other: Place | undefined): boolean {
  return one?.id === other?.id;
}

export async function currentPlace(): Promise<Place> {
  return (await readPlaces())[0] ?? null;
}

export async function accessTo(place: Place): Promise<PlaceAccess> {
  if (place === null) return "ok";
  try {
    if ((await permissions(place.folder).queryPermission({ mode: "readwrite" })) !== "granted") return "ask";
    await place.folder.keys().next();
    return "ok";
  } catch {
    return "gone";
  }
}

/** Only after a click. */
export async function askForAccess(): Promise<void> {
  const place = await currentPlace();
  if (place !== null) await permissions(place.folder).requestPermission({ mode: "readwrite" });
}

async function ownFolder(parent: FileSystemDirectoryHandle): Promise<FileSystemDirectoryHandle> {
  for (let number = 1; ; number += 1) {
    const name = number === 1 ? FOLDER : `${FOLDER} ${number}`;
    try {
      // Another browser or another app may use it; both would delete the songs of the other one.
      await parent.getDirectoryHandle(name);
    } catch (error) {
      const { name: reason } = error as DOMException;
      if (reason === "NotFoundError") return parent.getDirectoryHandle(name, { create: true });
      if (reason !== "TypeMismatchError") throw error;
    }
  }
}

/** Only after a click. False when the user picked nothing. */
export async function chooseFolder(): Promise<boolean> {
  let parent: FileSystemDirectoryHandle;
  try {
    parent = await picker()!({ id: "homejam-downloads", mode: "readwrite", startIn: "music" });
  } catch (error) {
    if ((error as DOMException).name === "AbortError") return false;
    throw error;
  }
  let known: FolderPlace | undefined;
  for (const place of await readPlaces()) {
    if (place === null) continue;
    if ((await place.parent.isSameEntry(parent)) || (await place.folder.isSameEntry(parent))) known = place;
  }
  const chosen: FolderPlace =
    known !== undefined && (await accessTo(known)) === "ok"
      ? known
      : { id: crypto.randomUUID(), parent, folder: await ownFolder(parent) };
  await updatePlaces((places) => [
    chosen,
    ...places.filter((place) => !samePlace(place, chosen) && (known === undefined || !samePlace(place, known))),
  ]);
  return true;
}

export async function chooseBrowserStorage(): Promise<void> {
  await updatePlaces((places) => [null, ...places.filter((place) => place !== null)]);
}

// --- songs -------------------------------------------------------------------------------------------------

export function offlineAudioUrl(youtubeId: string): string {
  return `/offline/audio/${youtubeId}.m4a`;
}

/**
 * After an update the page is new at once, but the service worker of the old version runs for some seconds more. It would not
 * find a song under its new name, so nothing gets one until then. Without a service worker no download plays anyway.
 */
export async function workerKnowsNames(): Promise<boolean> {
  if (!navigator.serviceWorker?.controller) return true;
  try {
    return (await fetch("/offline/audio/names")).ok;
  } catch {
    // The browser puts the update off for minutes while the old one is busy, for example with music.
    void navigator.serviceWorker.getRegistration?.().then((registration) => registration?.update()).catch(() => undefined);
    return false;
  }
}

/** The path of a song in the storage of the browser. In a folder only downloads from before 2027 are called that. */
export const plainPath = (youtubeId: string): string => `${youtubeId}.m4a`;

function idFromPlainPath(path: string): string | null {
  return /^([\w-]+)\.m4a$/.exec(path)?.[1] ?? null;
}

type Names = Record<string, Record<string, string>>;

async function readNames(place: FolderPlace): Promise<Record<string, string>> {
  const names = await withStore("readonly", (store) => done(store.get(FILES_KEY)));
  return (names as Names | undefined)?.[place.id] ?? {};
}

/** The song at the path, or null when there is none any more. */
async function noteName(place: FolderPlace, path: string, id: string | null): Promise<void> {
  await withStore("readwrite", async (store) => {
    const names = ((await done(store.get(FILES_KEY))) as Names | undefined) ?? {};
    const own = { ...names[place.id] };
    if (id === null) delete own[path];
    else own[path] = id;
    await done(store.put({ ...names, [place.id]: own }, FILES_KEY));
  });
}

export interface StoredSong {
  id: string;
  /** Null where nobody knows without reading it. */
  size: number | null;
}

function split(path: string): [folder: string | null, name: string] {
  const at = path.lastIndexOf("/");
  return at === -1 ? [null, path] : [path.slice(0, at), path.slice(at + 1)];
}

async function folderOf(place: FolderPlace, path: string, create = false): Promise<FileSystemDirectoryHandle> {
  const [folder] = split(path);
  return folder === null ? place.folder : await place.folder.getDirectoryHandle(folder, { create });
}

/** The complete songs by their path. Fails when the place cannot be reached. */
export async function songsIn(place: Place): Promise<Map<string, StoredSong>> {
  const songs = new Map<string, StoredSong>();
  if (place === null) {
    const cache = await caches.open(AUDIO_CACHE);
    for (const { url } of await cache.keys()) {
      const path = decodeURIComponent(url.split("/").pop() ?? "");
      const id = idFromPlainPath(path);
      if (id !== null) songs.set(path, { id, size: null });
    }
    return songs;
  }
  const names = new Map(Object.entries(await readNames(place)));
  const folders = new Set([...names.keys()].map((path) => split(path)[0]));
  async function look(prefix: string, folder: FileSystemDirectoryHandle): Promise<void> {
    for await (const [name, handle] of folder.entries()) {
      const path = prefix + name;
      if (handle.kind === "directory") {
        if (prefix === "" && folders.has(name)) await look(`${name}/`, handle as FileSystemDirectoryHandle);
        continue;
      }
      const id = names.get(path) ?? (prefix === "" ? idFromPlainPath(name) : null);
      if (id === null) continue;
      const { size } = await (handle as FileSystemFileHandle).getFile();
      // An empty one is left when the browser is closed during a download.
      if (size > 0) songs.set(path, { id, size });
    }
  }
  await look("", place.folder);
  return songs;
}

export async function writeSong(
  place: Place,
  path: string,
  id: string,
  body: ReadableStream | null,
  size: number,
): Promise<void> {
  if (place === null) {
    const cache = await caches.open(AUDIO_CACHE);
    const headers = { "Content-Type": "audio/mp4", "Content-Length": String(size) };
    await cache.put(offlineAudioUrl(id), new Response(body, { headers }));
    return;
  }
  // Whatever has the name now is not this song, and the name is noted before the song is there.
  if ((await readNames(place))[path] !== id) await removeSong(place, path).catch(() => undefined);
  await noteName(place, path, id);
  const folder = await folderOf(place, path, true);
  const file = await folder.getFileHandle(split(path)[1], { create: true });
  try {
    // The browser writes next to the file and replaces it at the end, so what is not empty is complete.
    await (body ?? new Blob().stream()).pipeTo(await file.createWritable());
  } catch (error) {
    await removeSong(place, path).catch(() => undefined);
    throw error;
  }
}

export async function readSong(place: Place, path: string): Promise<{ body: ReadableStream | null; size: number } | null> {
  if (place !== null) {
    const file = await (await (await folderOf(place, path)).getFileHandle(split(path)[1])).getFile();
    return { body: file.stream(), size: file.size };
  }
  const stored = await (await caches.open(AUDIO_CACHE)).match(`/offline/audio/${path}`);
  return stored ? { body: stored.body, size: Number(stored.headers.get("Content-Length")) } : null;
}

/** Also its folder when that is empty now. */
export async function removeSong(place: Place, path: string): Promise<void> {
  if (place === null) {
    await (await caches.open(AUDIO_CACHE)).delete(`/offline/audio/${path}`);
    return;
  }
  const [folder, name] = split(path);
  try {
    await (await folderOf(place, path)).removeEntry(name);
    if (folder !== null) await place.folder.removeEntry(folder).catch(() => undefined);
  } catch (error) {
    if ((error as DOMException).name !== "NotFoundError" || (await accessTo(place)) !== "ok") throw error;
  }
  await noteName(place, path, null);
}

/** Every song that can be played now. */
export async function storedIds(): Promise<Set<string>> {
  const ids = new Set<string>();
  for (const place of await readPlaces()) {
    try {
      for (const { id } of (await songsIn(place)).values()) ids.add(id);
    } catch {
      // `accessTo` says why.
    }
  }
  return ids;
}

export async function deleteSongs(): Promise<void> {
  for (const place of await readPlaces()) {
    if (place === null) {
      await caches.delete(AUDIO_CACHE);
      continue;
    }
    try {
      for (const path of (await songsIn(place)).keys()) await removeSong(place, path);
    } catch {
      // As above.
    }
  }
}

/** Nothing of ours lies in it any more. */
export async function leavePlace(place: Place): Promise<void> {
  if (place === null) await caches.delete(AUDIO_CACHE);
  // Not when somebody put something else into it.
  else await place.parent.removeEntry(place.folder.name).catch(() => undefined);
  await updatePlaces((places) => places.filter((other, index) => index === 0 || !samePlace(other, place)));
}
