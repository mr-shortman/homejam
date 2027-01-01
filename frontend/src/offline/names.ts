/**
 * What downloads are called in a folder of the user, so that they are found without this app: a folder for each list, and in it
 * "Artist - Title". `DownloadNames.kt` and `DownloadNames.swift` do the same, see `shared/download-names.json`.
 */
import type { Track } from "../lib/types";
import type { OfflineSource } from "./files";

/** `best`: FLAC for the songs that have it. */
export type SongFormat = "aac" | "best" | "mp3";

/** The folders without a name of their own. */
export interface FolderNames {
  liked: string;
  singles: string;
}

/** As `filing.py`: file systems allow 255 bytes, and there are endings and numbers. */
const MAX_NAME_BYTES = 180;
// eslint-disable-next-line no-control-regex
const FORBIDDEN = /[<>:"/\\|?*\x00-\x1f\x7f]/g;
/** Windows cannot open these, also with an ending. */
const RESERVED = /^(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?$/i;

function withoutEnd(name: string): string {
  return name.replace(/[. ]+$/, "");
}

/** One part of a path that Linux, macOS, Windows and network drives accept. */
function safeName(text: string): string {
  let name = text.normalize("NFC").replace(FORBIDDEN, "_").replace(/\s+/g, " ").trim();
  name = withoutEnd(name.replace(/^\.+/, (dots) => "_".repeat(dots.length)));
  const encoder = new TextEncoder();
  if (encoder.encode(name).length > MAX_NAME_BYTES) {
    let bytes = 0;
    let end = 0;
    for (const letter of name) {
      bytes += encoder.encode(letter).length;
      if (bytes > MAX_NAME_BYTES) break;
      end += letter.length;
    }
    name = withoutEnd(name.slice(0, end));
  }
  return name === "" || RESERVED.test(name) ? `_${name}` : name;
}

/** With a number when something else has the name. Most drives of players do not tell "a" from "A". */
function freeName(text: string, taken: Set<string>): string {
  const plain = safeName(text);
  let name = plain;
  for (let number = 2; taken.has(name.toLowerCase()); number += 1) name = `${plain} (${number})`;
  taken.add(name.toLowerCase());
  return name;
}

function endingOf(track: Track, format: SongFormat): string {
  if (format === "mp3") return "mp3";
  return format === "best" && track.source_audio?.flac ? "flac" : "m4a";
}

const ORDER = { liked: 0, track: 1, playlist: 2, album: 3 };

/** The path of every file the user wants, `Folder/Artist - Title.m4a`. The older one of two equal names keeps it. */
export function downloadPaths(sources: OfflineSource[], format: SongFormat, names: FolderNames): Map<string, Track> {
  const singles = sources.filter((source) => source.type === "track");
  const lists = sources
    .filter((source) => source.type !== "track")
    .map(({ type, id, name, album, tracks }) => ({
      order: ORDER[type],
      id: id ?? 0,
      name: type === "liked" ? names.liked : album ? `${album.artist.name} - ${name}` : name,
      tracks,
    }));
  if (singles.length > 0) {
    lists.push({ order: ORDER.track, id: 0, name: names.singles, tracks: singles.flatMap(({ tracks }) => tracks) });
  }
  lists.sort((a, b) => a.order - b.order || a.id - b.id);
  const paths = new Map<string, Track>();
  const folders = new Set<string>();
  for (const list of lists) {
    const folder = freeName(list.name, folders);
    const songs = new Map(list.tracks.filter(({ status }) => status === "ready").map((track) => [track.id, track]));
    const taken = new Set<string>();
    for (const track of [...songs.values()].sort((a, b) => a.id - b.id)) {
      paths.set(`${folder}/${freeName(`${track.artist.name} - ${track.title}`, taken)}.${endingOf(track, format)}`, track);
    }
  }
  return paths;
}
