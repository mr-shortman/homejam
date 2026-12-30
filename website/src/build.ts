/** Writes the website to `dist/`. Every link in it is relative, so it works at any address and also straight from the disk. */
import { copyFileSync, cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { join } from "node:path";
import type { SearchIndex } from "./client/search.ts";
import { type Page, readPages } from "./content.ts";
import { contentPage, plainPage } from "./layout.ts";
import { LOCALES, REPO, ROOT, texts } from "./locale.ts";
import { CHAPTERS, SITE_URL, SLUGS } from "./site.ts";

export const DIST = join(ROOT, "dist");

/** In this order: each one may use what the ones before it export. */
const CLIENT = ["frontend/src/lib/fuzzy.ts", "website/src/client/search.ts", "website/src/client/planner.ts", "website/src/client/main.ts"];

export function searchIndex(locale: string, pages: Page[]): SearchIndex {
  const { chapters, search } = texts(locale);
  return {
    stopWords: search.stopWords,
    synonyms: search.synonyms,
    endings: search.endings,
    chapters: CHAPTERS.map(({ id }) => ({ id, title: chapters[id] })),
    pages: pages.map(({ slug, title, chapter }) => ({ slug, title, chapter: chapter.id })),
    sections: pages.flatMap((page, p) =>
      page.sections
        .filter((section) => section.id === "" || section.text !== "")
        .map((section) => {
          const intro = section.id === "";
          return {
            p,
            i: section.id,
            t: section.title,
            a: section.also,
            x: (intro ? `${page.description} ` : "") + section.text.trim(),
            h: (intro ? `<p>${page.description}</p>` : "") + section.preview,
          };
        }),
    ),
  };
}

/** One classic script: modules do not load from the disk, and there is no bundler. Every file keeps a scope of its own. */
function client(): string {
  const parts = CLIENT.map((file) => {
    const source = stripTypeScriptTypes(readFileSync(join(REPO, file), "utf8")).replace(/^import[\s\S]*?from\s+"[^"]+";$/gm, "");
    const names = [...source.matchAll(/^export (?:const|function|class) (\w+)/gm)].map((match) => match[1]);
    const body = source.replace(/^export (?=const|function|class)/gm, "");
    return `const { ${names.join(", ")} } = (() => {\n${body}\nreturn { ${names.join(", ")} };\n})();`;
  });
  return `(() => {\n"use strict";\n${parts.join("\n")}\n})();\n`;
}

/** Both the project URL and /docs/ open the guide in one step. The language switch remembers a choice. */
function entry(prefix: string, locales: readonly string[]): string {
  const fallback = `${prefix}${locales[0]}/overview.html`;
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Homejam Docs</title>
<link rel="canonical" href="${SITE_URL}">
<script>
const languages = ${JSON.stringify(locales)};
let selected;
try { selected = localStorage.getItem("hj-docs-language"); } catch {}
const preferred = (navigator.languages || []).map(tag => tag.toLowerCase().split("-")[0].replace(/^n[bn]$/, "no"));
const language = languages.includes(selected) ? selected : preferred.find(code => languages.includes(code)) || languages[0];
location.replace("${prefix}" + language + "/overview.html" + location.search + location.hash);
</script>
<noscript><meta http-equiv="refresh" content="0;url=${fallback}"></noscript>
</head><body><a href="${fallback}">Homejam Docs</a></body></html>
`;
}

/** @param locales only these, for a quick look while translating */
export function build(locales: readonly string[] = LOCALES, dist = DIST): void {
  const docs = join(dist, "docs");
  rmSync(dist, { recursive: true, force: true });
  mkdirSync(join(docs, "fonts"), { recursive: true });
  const write = (file: string, text: string) => writeFileSync(join(docs, file), text);

  for (const locale of locales) {
    const pages = readPages(locale);
    mkdirSync(join(docs, locale));
    for (const page of pages) write(`${locale}/${page.slug}.html`, contentPage(locale, pages, page));
    const { client, planner } = texts(locale);
    write(`${locale}/texts.js`, `window.homejamTexts=${JSON.stringify({ client, planner })};`);
    write(`${locale}/search-index.js`, `window.homejamDocs=${JSON.stringify(searchIndex(locale, pages)).replace(/</g, "\\u003c")};`);
  }

  write("client.js", client());
  copyFileSync(join(ROOT, "src/style.css"), join(docs, "style.css"));
  copyFileSync(join(REPO, "assets/icon.svg"), join(docs, "icon.svg"));
  copyFileSync(join(REPO, "frontend/public/icons/icon-512.png"), join(docs, "icon.png"));
  for (const font of ["instrument-sans-latin.woff2", "instrument-sans-latin-ext.woff2", "OFL.txt"]) {
    copyFileSync(join(REPO, "frontend/src/fonts", font), join(docs, "fonts", font));
  }
  cpSync(join(ROOT, "images"), join(docs, "images"), { recursive: true });

  writeFileSync(join(dist, "index.html"), entry("docs/", locales));
  write("index.html", entry("", locales));
  const { ui } = texts("en");
  const missing = `<h1>${ui.notFound}</h1><p>${ui.notFoundText} <a href="${SITE_URL}">${ui.home}</a></p>`;
  writeFileSync(join(dist, "404.html"), plainPage("404", missing, SITE_URL));
  const files = locales.flatMap((l) => SLUGS.map((slug) => `<url><loc>${SITE_URL}${l}/${slug}.html</loc></url>`));
  writeFileSync(join(dist, "sitemap.xml"), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${files.join("")}</urlset>\n`);
  writeFileSync(join(dist, ".nojekyll"), "");
}

if (import.meta.main) {
  build();
  console.log(`${LOCALES.length * SLUGS.length} pages in ${join(DIST, "docs")}`);
}
