/** The HTML around the content. */
import type { Page } from "./content.ts";
import { LOGO } from "./drawings.ts";
import { LOCALES, nameOf, texts } from "./locale.ts";
import { escapeHtml } from "./markdown.ts";
import { ANSWERS, areaOf, AREAS, REPOSITORY, SITE_URL, type Area, type Chapter } from "./site.ts";

const icon = (path: string) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${path}</svg>`;
export const ICONS = {
  search: icon('<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>'),
  menu: icon('<path d="M4 7h16M4 12h16M4 17h16"/>'),
  theme: icon('<circle cx="12" cy="12" r="8.500"/><path d="M12 3.500a8.500 8.500 0 0 1 0 17z" fill="currentColor"/>'),
  globe: icon('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18"/>'),
  close: icon('<path d="M6 6l12 12M18 6L6 18"/>'),
  next: icon('<path d="M5 12h14M13 6l6 6-6 6"/>'),
  back: icon('<path d="M19 12H5M11 6l-6 6 6 6"/>'),
  pencil: icon('<path d="M4 20l1-4.500L16.500 4l3.500 3.500L8.500 19z"/>'),
  chevron: icon('<path d="M7 10l5 5 5-5"/>'),
  disk: icon('<ellipse cx="12" cy="6" rx="7.500" ry="3"/><path d="M4.500 6v12c0 1.700 3.400 3 7.500 3s7.500-1.300 7.500-3V6M4.500 12c0 1.700 3.400 3 7.500 3s7.500-1.300 7.500-3"/>'),
  waves: icon('<path d="M4 10v4M8 6.500v11M12 3.500v17M16 7.500v9M20 10v4"/>'),
  speaker: icon('<rect x="5.500" y="2.500" width="13" height="19" rx="2.500"/><circle cx="12" cy="14.500" r="3.500"/><path d="M12 6.800v.1"/>'),
  play: '<svg class="i solid" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.500v13l10.500-6.500z"/></svg>',
};

/** Before the first paint, so that nothing flashes. */
const EARLY_SCRIPT =
  'try{var r=document.documentElement,t=localStorage.getItem("hj-docs-theme"),c=(localStorage.getItem("hj-docs-color")||"").split(" ");if(t)r.dataset.theme=t;if(c[1]){r.style.setProperty("--hue",c[0]);r.style.setProperty("--tint",c[1])}}catch(e){}';
/** Browsers that know this load a page while the pointer is still on its link. */
const SPECULATION = JSON.stringify({ prerender: [{ where: { selector_matches: "main a, .side a, .areas a" }, eagerness: "moderate" }] });

interface Frame {
  locale: string;
  /** File in the folder of the language. */
  file: string;
  title: string;
  description: string;
  area: Area | null;
  body: string;
  kind: "home" | "page";
}

/** The questions of the start page with their answers, also in the empty search. */
function often(locale: string): string {
  return texts(locale)
    .questions.map((text, index) => `<li><a href="${ANSWERS[index]}">${escapeHtml(text)}</a></li>`)
    .join("");
}

function languageMenu(locale: string, file: string): string {
  const items = LOCALES.map((other) => ({ other, name: nameOf(other) }))
    .sort((a, b) => a.name.localeCompare(b.name, "en"))
    .map(
      ({ other, name }) =>
        `<li><a href="../${other}/${file}" hreflang="${other}" lang="${other}" data-lang="${other}"${other === locale ? ' aria-current="true"' : ""}>${escapeHtml(name)}</a></li>`,
    );
  return `<details class="pop languages"><summary aria-label="${texts(locale).ui.language}">${ICONS.globe}<span>${escapeHtml(nameOf(locale))}</span>${ICONS.chevron}</summary><ul>${items.join("")}</ul></details>`;
}

export const firstPage = (area: Area) => `${area.chapters[0]?.pages[0]}.html`;

function areaLinks(locale: string, current: Area | null): string {
  return AREAS.map(
    (area) => `<a href="${firstPage(area)}"${area === current ? ' aria-current="true"' : ""}>${escapeHtml(texts(locale).areas[area.id].title)}</a>`,
  ).join("");
}

function searchDialog(locale: string): string {
  const s = texts(locale).ui;
  const keys = escapeHtml(s.keys).replace(/\[(.+?)\]/g, "<kbd>$1</kbd>");
  return `<dialog class="search" id="search" aria-label="${s.search}">
  <form role="search" method="dialog">
    ${ICONS.search}
    <input id="search-input" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" placeholder="${s.searchPlaceholder}" aria-label="${s.search}" role="combobox" aria-expanded="true" aria-controls="search-results" aria-autocomplete="list">
    <button type="button" data-close aria-label="${s.close}">${ICONS.close}</button>
  </form>
  <div class="chips" data-chips hidden></div>
  <div class="search-body">
    <div class="search-list">
      <p class="search-note" data-note role="status"></p>
      <ul id="search-results" role="listbox" aria-label="${s.results}" data-results></ul>
      <div data-start><div data-recent hidden><p>${s.recent}</p><ul></ul></div><p>${s.popular}</p><ul>${often(locale)}</ul></div>
    </div>
    <article class="preview prose" data-preview hidden></article>
  </div>
  <p class="search-keys">${keys}</p>
</dialog>`;
}

export function frame({ locale, file, title, description, area, body, kind }: Frame): string {
  const s = texts(locale).ui;
  const full = kind === "home" ? `${s.name}: ${s.tagline}` : `${title} · ${s.name}`;
  const links = LOCALES.map((l) => `<link rel="alternate" hreflang="${l}" href="${SITE_URL}${l}/${file}">`).join("");
  return `<!doctype html>
<html lang="${locale}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${escapeHtml(full)}</title>
<meta name="description" content="${escapeHtml(description)}">
<meta property="og:title" content="${escapeHtml(title)}">
<meta property="og:description" content="${escapeHtml(description)}">
<meta property="og:type" content="website">
<meta property="og:image" content="${SITE_URL}images/en/stage-harbor-dark.webp">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="${SITE_URL}${locale}/${file}">
${links}
<link rel="icon" href="../icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="../icon.png">
<link rel="preload" href="../fonts/instrument-sans-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="../style.css">
<script>${EARLY_SCRIPT}</script>
<script src="texts.js" defer></script>
<script src="../client.js" defer></script>
<script type="speculationrules">${SPECULATION}</script>
</head>
<body class="${kind}">
<a class="skip" href="#content">${s.skip}</a>
<header class="top">
  ${kind === "page" ? `<button type="button" class="round menu-button" data-menu aria-expanded="false" aria-controls="nav" aria-label="${s.menu}">${ICONS.menu}</button>` : ""}
  <a class="brand" href="index.html">${LOGO}<span>${s.name}</span></a>
  <nav class="areas" aria-label="${s.areas}">${areaLinks(locale, area)}</nav>
  <button type="button" class="search-button" data-search>${ICONS.search}<span>${s.search}</span><kbd>/</kbd></button>
  ${languageMenu(locale, file)}
  <button type="button" class="round" data-theme-toggle aria-label="${s.appearance}" title="${s.appearance}">${ICONS.theme}</button>
</header>
${body}
${searchDialog(locale)}
</body>
</html>
`;
}

export function footer(locale: string): string {
  const s = texts(locale).ui;
  return `<footer class="foot"><p>${s.license} ${s.legal}</p><a href="${REPOSITORY}">${s.source}</a></footer>`;
}

export function pageLinks(slugs: readonly string[], pages: Page[], current?: Page): string {
  return slugs
    .map((slug) => pages.find((page) => page.slug === slug))
    .map((page) => (page ? `<li><a href="${page.slug}.html"${page === current ? ' aria-current="page"' : ""}>${escapeHtml(page.title)}</a></li>` : ""))
    .join("");
}

export function contentPage(locale: string, pages: Page[], page: Page): string {
  const { ui: s, chapters, areas } = texts(locale);
  const area = areaOf(page.chapter);
  const at = pages.indexOf(page);
  const toc = page.sections.filter((section) => section.id !== "" && section.level === 2);
  const step = (target: Page | undefined, label: string, kind: "before" | "after") =>
    target
      ? `<a class="${kind}" href="${target.slug}.html" rel="${kind === "before" ? "prev" : "next"}">${kind === "before" ? ICONS.back : ""}<span><small>${label}</small>${escapeHtml(target.title)}</span>${kind === "after" ? ICONS.next : ""}</a>`
      : "<span></span>";
  const nameOfChapter = (chapter: Chapter) => escapeHtml(area.chapters.length === 1 ? areas[area.id].title : chapters[chapter.id]);
  const edit = `<a class="edit" href="${REPOSITORY}/edit/develop/website/content/${locale}/${page.slug}.md">${ICONS.pencil}${s.edit}</a>`;
  const body = `<div class="shell">
  <nav class="side" id="nav" aria-label="${s.menu}">
    <div class="side-areas">${areaLinks(locale, area)}</div>
    ${area.chapters.map((chapter) => `<section><h2>${nameOfChapter(chapter)}</h2><ul>${pageLinks(chapter.pages, pages, page)}</ul></section>`).join("")}
  </nav>
  <div class="sheet">
    <main id="content">
      <header class="page-head">
        <p class="crumbs">${nameOfChapter(page.chapter)}</p>
        <h1>${escapeHtml(page.title)}</h1>
        <p class="lead">${escapeHtml(page.description)}</p>
      </header>
      ${page.outdated ? `<p class="outdated">${s.outdated} <a href="../en/${page.slug}.html" hreflang="en">${s.outdatedLink}</a></p>` : ""}
      <div class="prose">${page.html}</div>
      <nav class="turn">${step(pages[at - 1], s.previous, "before")}${step(pages[at + 1], s.next, "after")}</nav>
      ${edit}
      ${footer(locale)}
    </main>
    <aside class="toc" aria-label="${s.onThisPage}">${
      toc.length > 1
        ? `<p>${s.onThisPage}</p><ul>${toc.map((section) => `<li><a href="#${section.id}">${escapeHtml(section.title)}</a></li>`).join("")}</ul>`
        : ""
    }${edit}</aside>
  </div>
</div>
<dialog class="zoom" id="zoom" aria-label="${s.enlarge}"><button type="button" class="round" data-close aria-label="${s.close}">${ICONS.close}</button><div></div></dialog>`;
  return frame({ locale, file: `${page.slug}.html`, title: page.title, description: page.description, area, body, kind: "page" });
}

/** The address without a language, and pages that do not exist. Both stand outside of the language folders. */
export function plainPage(title: string, inner: string, base: string, head = ""): string {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${escapeHtml(title)}</title>
<link rel="icon" href="${base}icon.svg" type="image/svg+xml"><link rel="stylesheet" href="${base}style.css">${head}</head>
<body class="plain"><main>${LOGO}${inner}</main></body></html>
`;
}
