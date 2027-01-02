/**
 * Brings the files on this device in line with what the user wants: `want` says which song should lie under which path of the
 * current place. A song that is here under another path or in an earlier place is copied, the rest is `missing`. A file that is
 * not wanted any more goes only when its song is complete under the new paths, so everything plays all the time.
 */
import {
  accessTo,
  currentPlace,
  leavePlace,
  readPlaces,
  readSong,
  removeSong,
  samePlace,
  songsIn,
  writeSong,
  type Place,
  type StoredSong,
} from "./places";

/** What lies in a place, by path and by id. */
class Shelved {
  private readonly byId = new Map<string, Set<string>>();

  constructor(
    readonly place: Place,
    private readonly songs: Map<string, StoredSong>,
  ) {
    for (const [path, { id }] of songs) this.note(id, path);
  }

  private note(id: string, path: string): void {
    const paths = this.byId.get(id);
    if (paths) paths.add(path);
    else this.byId.set(id, new Set([path]));
  }

  get ids(): string[] {
    return [...this.byId.keys()];
  }

  get isEmpty(): boolean {
    return this.songs.size === 0;
  }

  idAt(path: string): string | undefined {
    return this.songs.get(path)?.id;
  }

  pathsOf(id: string): string[] {
    return [...(this.byId.get(id) ?? [])];
  }

  /** Null where the place does not tell. */
  sizeOf(id: string): number | null {
    const sizes = this.pathsOf(id).map((path) => this.songs.get(path)?.size ?? null);
    return sizes.every((size) => size !== null) ? sizes.reduce((sum, size) => sum + size, 0) : null;
  }

  private strike(path: string): void {
    const id = this.idAt(path);
    if (id === undefined) return;
    this.songs.delete(path);
    const paths = this.byId.get(id);
    paths?.delete(path);
    if (paths?.size === 0) this.byId.delete(id);
  }

  async write(path: string, id: string, body: ReadableStream | null, size: number): Promise<void> {
    this.strike(path);
    await writeSong(this.place, path, id, body, size);
    this.songs.set(path, { id, size: this.place === null ? null : size });
    this.note(id, path);
  }

  /** What cannot be deleted now is tried again next time. */
  async remove(path: string): Promise<void> {
    try {
      await removeSong(this.place, path);
      this.strike(path);
    } catch {
      // Not reachable any more, or in use.
    }
  }
}

const fileName = (path: string): string => path.slice(path.lastIndexOf("/") + 1);

export class Shelf {
  private wanted = new Map<string, string>();
  private paths = new Map<string, string[]>();

  private constructor(
    private readonly current: Shelved,
    private earlier: Shelved[],
  ) {}

  /** Null when the current place cannot be reached. */
  static async open(): Promise<Shelf | null> {
    const [current = null, ...earlier] = await readPlaces();
    if ((await accessTo(current)) !== "ok") return null;
    const reached: Shelved[] = [];
    for (const place of earlier) {
      if ((await accessTo(place)) === "ok") reached.push(new Shelved(place, await songsIn(place)));
    }
    return new Shelf(new Shelved(current, await songsIn(current)), reached);
  }

  /** YouTube ids by path. */
  want(wanted: Map<string, string>): void {
    this.wanted = wanted;
    this.paths = new Map();
    for (const [path, id] of wanted) this.paths.set(id, [...(this.paths.get(id) ?? []), path]);
  }

  private all(): Shelved[] {
    return [this.current, ...this.earlier];
  }

  private has(path: string, id: string): boolean {
    return this.current.idAt(path) === id;
  }

  /** Bytes by YouTube id, null where the place does not tell. */
  stored(): Map<string, number | null> {
    const sizes = new Map<string, number | null>();
    for (const shelved of this.all()) {
      for (const id of shelved.ids) if (!sizes.has(id)) sizes.set(id, shelved.sizeOf(id));
    }
    return sizes;
  }

  missing(): [path: string, id: string][] {
    return [...this.wanted].filter(([path, id]) => !this.has(path, id));
  }

  async save(path: string, id: string, body: ReadableStream | null, size: number): Promise<void> {
    await this.current.write(path, id, body, size);
    await this.settleSong(id);
  }

  /** A file with tags is good for every folder that wants it under the same name. The browser takes every AAC file. */
  private copyFor(path: string, id: string): [Shelved, string] | null {
    const name = fileName(path);
    for (const shelved of this.all()) {
      const found = shelved
        .pathsOf(id)
        .find((other) => (this.isPlain ? other.endsWith(".m4a") : other.includes("/") && fileName(other) === name));
      if (found !== undefined) return [shelved, found];
    }
    return null;
  }

  private async settleSong(id: string): Promise<void> {
    const paths = this.paths.get(id) ?? [];
    for (const path of paths) {
      if (this.has(path, id)) continue;
      const found = this.copyFor(path, id);
      const song = found && (await readSong(found[0].place, found[1]).catch(() => null));
      if (song) await this.current.write(path, id, song.body, song.size);
    }
    if (paths.some((path) => !this.has(path, id))) return;
    for (const shelved of this.all()) {
      for (const path of shelved.pathsOf(id)) {
        if (shelved !== this.current || this.wanted.get(path) !== id) await shelved.remove(path);
      }
    }
  }

  /** Everything that needs no network. Fails when there is no room for a copy. */
  async settle(): Promise<void> {
    for (const id of new Set(this.all().flatMap(({ ids }) => ids))) {
      // The user chose another place meanwhile.
      if (!samePlace(await currentPlace(), this.current.place)) return;
      await this.settleSong(id);
    }
    await this.leaveEmpty();
  }

  /** Forgets the earlier places that have no song any more. */
  async leaveEmpty(): Promise<void> {
    for (const shelved of this.earlier.filter(({ isEmpty }) => isEmpty)) {
      await leavePlace(shelved.place);
      this.earlier = this.earlier.filter((other) => other !== shelved);
    }
  }

  /** The player could not play it. */
  async forget(id: string): Promise<void> {
    for (const shelved of this.all()) for (const path of shelved.pathsOf(id)) await shelved.remove(path);
  }

  /** The storage of the browser, where a song is called by its id. */
  get isPlain(): boolean {
    return this.current.place === null;
  }
}
