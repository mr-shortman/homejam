/** What the website consists of: its areas, their chapters and pages. A page is `content/<locale>/<slug>.md`. */
import type en from "../content/en/locale.json";

/** Where it is published. Only for the tags that need a full address; every link on the pages is relative. */
const base = process.env["PAGES_BASE_URL"] || "https://mr-shortman.github.io/homejam";
export const SITE_URL = `${base.replace(/\/$/, "")}/docs/`;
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
      { id: "install", pages: ["plan", "server", "access", "by-hand", "database", "apps", "accounts"] },
      { id: "extras", pages: ["speakers", "snapcast", "analyzer", "nodes"] },
    ],
  },
  {
    id: "use",
    chapters: [
      { id: "music", pages: ["search", "spotify", "import-export", "own-files", "folders", "downloads", "quality"] },
      { id: "listen", pages: ["player", "devices", "radio", "home", "explore", "offline", "party", "sound-search"] },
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

/** Pages and sections that answer the suggested questions in the search, in the order of `questions` in `locale.json`. */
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
