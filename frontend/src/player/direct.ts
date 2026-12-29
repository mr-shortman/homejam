/**
 * Songs may come directly from a node with a faster line than the server (`node_music.py`). `direct=1` tells the server
 * that this player can follow the way there; for a song that no node has it answers as always. When the way does not
 * work, the same address without it does.
 */
const REST_MS = 10 * 60_000;
/** So many songs in a row that only came without it: then something is in the way, for example a company network. */
const FAILURES = 3;
/** Without the first bytes after this time the node is probably gone, and the browser would wait for minutes. */
export const DIRECT_WAIT_MS = 7_000;

/** The server says whether there is such a node at all. */
let available = false;
const failed = new Set<string>();
let inARow = 0;
let restsUntil = 0;

/** The address of a stream, asking for a node unless that failed. */
export function directUrl(url: string, songId: string): string {
  return !available || failed.has(songId) || Date.now() < restsUntil ? url : `${url}&direct=1`;
}

export function setDirectAvailable(value: boolean): void {
  available = value;
}

export function isDirect(url: string): boolean {
  return url.includes("/api/tracks/") && url.includes("&direct=1");
}

export function directWorked(): void {
  inARow = 0;
}

export function directFailed(songId: string): void {
  failed.add(songId);
  inARow += 1;
  if (inARow < FAILURES) return;
  restsUntil = Date.now() + REST_MS;
  inARow = 0;
  failed.clear();
}

/** Another network, another chance. */
export function resetDirect(): void {
  failed.clear();
  inARow = 0;
  restsUntil = 0;
}
