/**
 * Songs may come directly from a node with a faster line than the server (`node_music.py`). `direct=1` tells the server
 * that this player can follow the way there; for a song that no node has it answers as always. When the way does not
 * work, the same address without it does. `prefer` says what this device wants first.
 */
import { create } from "zustand";

const STORAGE_KEY = "bs.songSource";
const REST_MS = 10 * 60_000;
/** So many songs in a row that only came without it: then something is in the way, for example a company network. */
const FAILURES = 3;
/** Without the first bytes after this time the node is probably gone, and the browser would wait for minutes. */
export const DIRECT_WAIT_MS = 7_000;

/** `auto`: the server decides. `server`: from there while its line has room. Otherwise the id of a node. */
export type SongSource = "auto" | "server" | `${number}`;

function load(): SongSource {
  try {
    const stored = localStorage.getItem(STORAGE_KEY) ?? "";
    return stored === "server" || /^\d+$/.test(stored) ? (stored as SongSource) : "auto";
  } catch {
    return "auto";
  }
}

/** Only of this browser: a phone may be nearer to a node than the computer at home. */
export const useSongSource = create<{ source: SongSource }>(() => ({ source: load() }));

/** Counts from the next song on. */
export function chooseSongSource(source: SongSource): void {
  try {
    if (source === "auto") localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, source);
  } catch {
    // storage unavailable: keep in memory only
  }
  useSongSource.setState({ source });
  resetDirect();
}

/** The server says whether there is such a node at all. */
let available = false;
const failed = new Set<string>();
let inARow = 0;
let restsUntil = 0;
/** The page only allows the nodes that were there when it was loaded, and one from the cache of the service worker none at all.
 * Nothing but loading it again changes that. */
let blockedByPage = false;

document.addEventListener("securitypolicyviolation", ({ effectiveDirective }) => {
  if (effectiveDirective === "media-src" || effectiveDirective === "connect-src") blockedByPage = true;
});

/** The address of a stream, asking for a node unless that failed. */
export function directUrl(url: string, songId: string): string {
  if (!available || blockedByPage || failed.has(songId) || Date.now() < restsUntil) return url;
  const { source } = useSongSource.getState();
  return source === "auto" ? `${url}&direct=1` : `${url}&direct=1&prefer=${source}`;
}

export function setDirectAvailable(value: boolean): void {
  available = value;
}

export function isDirect(url: string): boolean {
  return url.includes("/api/tracks/") && url.includes("&direct=1");
}

/** Where the server says to which node it sends a player that asks for the stream `url`, if to any. */
export function wayToNode(trackId: number, url: string): string {
  const prefer = /&prefer=(\w+)/.exec(url)?.[1];
  return `/api/tracks/${trackId}/direct?lossless=${url.includes("/stream.flac?")}${prefer ? `&prefer=${prefer}` : ""}`;
}

export function directWorked(): void {
  inARow = 0;
}

/** From now on this song comes from the server. That says nothing about the nodes yet. */
export function withoutNode(songId: string): void {
  failed.add(songId);
}

export function directFailed(songId: string): void {
  withoutNode(songId);
  inARow += 1;
  if (inARow < FAILURES) return;
  restsUntil = Date.now() + REST_MS;
  inARow = 0;
  failed.clear();
}

/** Another network or another wish, another chance. */
export function resetDirect(): void {
  failed.clear();
  inARow = 0;
  restsUntil = 0;
}
