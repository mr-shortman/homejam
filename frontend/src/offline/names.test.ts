import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import type { Track } from "../lib/types";
import type { OfflineSource } from "./files";
import { downloadPaths, type SongFormat } from "./names";

interface Case {
  why: string;
  format: SongFormat;
  sources: { key: string; name: string; artist?: string; tracks: [number, string, string, boolean][] }[];
  files: Record<string, number>;
}

const cases = JSON.parse(readFileSync(resolve(process.cwd(), "../shared/download-names.json"), "utf-8")) as Case[];

describe("names of downloads", () => {
  it.each(cases)("$why", ({ format, sources, files }) => {
    const wanted = sources.map(({ key, name, artist, tracks }) => {
      const [type, id] = key.split(":");
      return {
        key,
        type,
        id: id === undefined ? null : Number(id),
        name,
        album: artist && { artist: { name: artist } },
        tracks: tracks.map(
          ([track, title, by, flac]) =>
            ({ id: track, title, artist: { name: by }, status: "ready", source_audio: { flac } }) as Track,
        ),
      } as OfflineSource;
    });
    const paths = downloadPaths(wanted, format, { liked: "Liked", singles: "Singles" });
    expect(Object.fromEntries([...paths].map(([path, { id }]) => [path, id]))).toEqual(files);
  });

  it("leaves out songs that are not ready", () => {
    const track = { id: 1, title: "A", artist: { name: "B" }, status: "pending" } as Track;
    const source: OfflineSource = { key: "track:1", type: "track", id: 1, name: "A", tracks: [track] };
    expect(downloadPaths([source], "aac", { liked: "", singles: "" }).size).toBe(0);
  });
});
