/** What the website consists of: its areas, their chapters and pages. A page is `content/<locale>/<slug>.md`. */
import type en from "../content/en/locale.json";

/** Where it is published. Only for the tags that need a full address; every link on the pages is relative. */
export const SITE_URL = "https://mr-shortman.github.io/homejam/";
export const REPOSITORY = "https://github.com/mr-shortman/homejam";

export interface Chapter {
  id: keyof typeof en.chapters;
  pages: string[];
}

/** What somebody came for. The top of every page leads to these, the side shows the chapters of the present one. */
export interface Area {
  id: keyof typeof en.areas;
  chapters: Chapter[];
}

export const AREAS: readonly Area[] = [
  {
    id: "setup",
    chapters: [
      { id: "start", pages: ["overview", "quickstart"] },
      { id: "install", pages: ["plan", "server", "access", "by-hand", "apps", "accounts"] },
      { id: "extras", pages: ["speakers", "snapcast", "analyzer"] },
    ],
  },
  {
    id: "use",
    chapters: [
      { id: "music", pages: ["search", "spotify", "own-files", "folders", "downloads", "quality"] },
      { id: "listen", pages: ["player", "devices", "radio", "home", "offline", "party", "sound-search"] },
      { id: "library", pages: ["library", "playlists", "edit-songs", "private", "settings"] },
    ],
  },
  { id: "run", chapters: [{ id: "operate", pages: ["commands", "updates", "backup", "move", "merge-servers", "admin", "security", "configuration"] }] },
  { id: "help", chapters: [{ id: "help", pages: ["troubleshooting", "errors", "glossary", "how-it-works", "contribute"] }] },
];

export const CHAPTERS: readonly Chapter[] = AREAS.flatMap((area) => area.chapters);

export function areaOf(chapter: Chapter): Area {
  const area = AREAS.find(({ chapters }) => chapters.includes(chapter));
  if (!area) throw new Error(`Chapter without an area: ${chapter.id}`);
  return area;
}

export const SLUGS: readonly string[] = CHAPTERS.flatMap((chapter) => chapter.pages);

/** Pages and sections that answer the questions of the start page, in the order of `questions` in `locale.json`. */
export const ANSWERS: readonly string[] = [
  "plan.html#hardware",
  "plan.html#address",
  "spotify.html",
  "downloads.html#pace",
  "offline.html",
  "private.html#invisible",
  "speakers.html#compare",
  "backup.html",
];

/** Invented albums of the demo server for the start page. Whoever picks a cover gives the website its accent, as in the app. */
export const COVERS = [
  { id: "harbor", album: 1, title: "Glass Harbor", colors: ["#0b3d91", "#35c4e8"], hue: 245, tint: 1 },
  { id: "neon", album: 2, title: "Slow Neon", colors: ["#5b1a8b", "#ff5fa2"], hue: 337, tint: 1 },
  { id: "orchard", album: 3, title: "Orchard Songs", colors: ["#1d5c2e", "#c9e265"], hue: 132, tint: 1 },
  { id: "ember", album: 4, title: "Ember", colors: ["#7a1f0a", "#ffb038"], hue: 56, tint: 1 },
] as const;

/** The song of the scene on the start page, from the first of these albums. */
export const SCENE_SONG = { title: "Low Tide", artist: "Mira Falk" } as const;
