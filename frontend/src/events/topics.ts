/** What the page knows of the data on the server, and which queries belong to a topic. */
import type { QueryKey } from "@tanstack/react-query";
import type { AliveAnswer, SyncEvent, Topic, Versions } from "../lib/types";

const LIBRARY_KEYS: QueryKey[] = [
  ["tracks"],
  ["track"],
  ["playlists"],
  ["playlist"],
  ["artists"],
  ["artist"],
  ["albums"],
  ["album"],
  ["likes"],
  ["history"],
  ["home"],
  ["search"],
  ["radio"],
  ["explore", "today"],
  ["explore", "mix"],
  ["explore", "list"],
];

/** Every query that may show data of the topic. */
export const TOPIC_KEYS: Record<Topic, QueryKey[]> = {
  // An import knows which of its songs are still missing, the page of an artist which releases are there.
  library: [...LIBRARY_KEYS, ["jobs"], ["job"], ["ytmusic", "artist"]],
  playlists: [["playlists"], ["playlist"], ["home"]],
  // Every list shows which tracks are liked.
  likes: LIBRARY_KEYS,
  // Playlists know when they were last heard.
  history: [["history"], ["home"], ["playlists"]],
  // The nodes that send songs come and go with `direct_songs` of the user.
  me: [["me"], ["song-nodes"]],
  devices: [["devices"], ["outputs"], ["bridges"], ["analyzers"], ["nodes"]],
  jobs: [["jobs"], ["job"]],
  spotify_imports: [["spotify-imports"], ["spotify-import"]],
  uploads: [["uploads"], ["music-folders"]],
  // Songs that are not in the library: the server also says with it that the explore page is there.
  radio: [["radio"], ["explore", "today"], ["explore", "heard"]],
};

export class KnownVersions {
  private epoch: string | null = null;
  private versions: Versions = {};

  /** The topics that changed while there was no stream; `null` when the server restarted. */
  sync({ epoch, versions }: Pick<SyncEvent, "epoch" | "versions">): Topic[] | null {
    const known = this.versions;
    const before = this.epoch;
    this.epoch = epoch;
    this.versions = { ...versions };
    if (before === null) return [];
    if (before !== epoch) return null;
    return (Object.keys(versions) as Topic[]).filter((topic) => versions[topic] !== known[topic]);
  }

  /** `id` of an event: `topic:version`. */
  see(id: string): void {
    const [topic, version] = id.split(":") as [Topic, string | undefined];
    if (version === undefined || !(topic in TOPIC_KEYS)) return;
    this.versions[topic] = Math.max(this.versions[topic] ?? 0, Number(version));
  }

  isCurrent({ epoch, versions }: AliveAnswer): boolean {
    return (
      epoch === this.epoch &&
      (Object.keys(versions) as Topic[]).every(
        (topic) => (this.versions[topic] ?? 0) >= (versions[topic] ?? 0),
      )
    );
  }
}
