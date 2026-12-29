/**
 * What the pages have to fulfil. The tests run it for all languages, and translators for theirs:
 *
 *   node src/check.ts it            problems of the Italian pages
 *   node src/check.ts               all languages, and which pages are older than the English ones
 *   node src/check.ts --stamp it    notes in every page of a language that it fits the present English one
 *   node src/check.ts --stamp it offline party       only these pages
 */
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { searchIndex } from "./build.ts";
import { createSearch } from "./client/search.ts";
import { fingerprint, readPages, type Page } from "./content.ts";
import { appLocale, CONTENT, LOCALES, REPO, ROOT, texts } from "./locale.ts";
import { SLUGS } from "./site.ts";

/** A question counts as answered when the right section is among so many first results. */
const NEAR_TOP = 3;
const UNTRANSLATED_WORDS = 7;

function read(...path: string[]): string {
  return readFileSync(join(REPO, ...path), "utf8");
}

/** All texts of the apps in one language: the buttons that pages name have to be among them. */
export function appTexts(locale: "en" | "de"): Set<string> {
  const found = new Set<string>();
  const files = readdirSync(join(REPO, "frontend/src"), { recursive: true, encoding: "utf8" });
  for (const file of files) {
    if (!/\.tsx?$/.test(file) || file.includes(".test.")) continue;
    const source = read("frontend/src", file);
    if (!source.includes("defineMessages(")) continue;
    const [, english = "", german = ""] = source.split(/^ {2}(?:en|de): \{/m);
    // On one line, or in a file of another shape: both languages together do no harm.
    const part = german === "" ? source : locale === "en" ? english : german;
    for (const match of part.matchAll(/"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'/g)) {
      found.add((match[1] ?? match[2] ?? "").replace(/\\(.)/g, "$1"));
    }
  }
  const android = read("android/app/src/main/res", locale === "en" ? "values" : "values-de", "strings.xml");
  for (const match of android.matchAll(/<(?:string|item)[^>]*>([^<]*)</g)) found.add((match[1] ?? "").replace(/\\(.)/g, "$1"));
  return found;
}

/** Commands without what a translator may change: comments and the names of placeholders. */
function commands(page: Page): string {
  return [...page.html.matchAll(/<pre[^>]*><code>([\s\S]*?)<\/code>/g)]
    .map((match) => (match[1] ?? "").replace(/<span class="comment">.*?<\/span>/g, "").replace(/&lt;.*?&gt;/g, "<>").replace(/[ \t]+$/gm, ""))
    .join("\n---\n");
}

function difference(own: string[], english: string[]): string {
  const missing = english.filter((item) => !own.includes(item));
  const extra = own.filter((item) => !english.includes(item));
  return [missing.length ? `missing ${missing.join(", ")}` : "", extra.length ? `not in English ${extra.join(", ")}` : ""].filter(Boolean).join("; ");
}

/** Same keys, same length of lists, same placeholders. */
function compareTexts(own: unknown, english: unknown, path: string, problems: string[]): void {
  if (typeof english === "string") {
    if (typeof own !== "string" || own.trim() === "") problems.push(`locale.json: ${path} is missing`);
    else {
      const marks = (text: string) => (text.match(/\{\w+\}|\[[^\]]+\]/g) ?? []).length;
      if (marks(own) !== marks(english)) problems.push(`locale.json: ${path} needs the same {…} and […] as in English`);
    }
    return;
  }
  if (typeof own !== "object" || own === null || Array.isArray(own) !== Array.isArray(english)) {
    problems.push(`locale.json: ${path} has another shape`);
    return;
  }
  const keys = Object.keys(english as object);
  const others = Object.keys(own);
  if (keys.length !== others.length || keys.some((key) => !others.includes(key))) {
    problems.push(`locale.json: ${path}: ${difference(others, keys) || "another number of entries"}`);
  }
  for (const key of keys) compareTexts((own as Record<string, unknown>)[key], (english as Record<string, unknown>)[key], path ? `${path}.${key}` : key, problems);
}

let englishPages: Page[] | null = null;

export function problemsOf(locale: string): string[] {
  const missing = SLUGS.filter((slug) => !existsSync(join(CONTENT, locale, `${slug}.md`)));
  if (missing.length > 0) return missing.map((slug) => `${slug}.md is missing`);
  const problems: string[] = [];
  const add = (page: Page, text: string) => {
    if (text !== "") problems.push(`${page.slug}.md: ${text}`);
  };

  englishPages ??= readPages("en");
  const english = englishPages;
  const pages = locale === "en" ? english : readPages(locale);
  const targets = new Set(pages.flatMap((page) => [page.slug, ...page.sections.filter((s) => s.id !== "").map((s) => `${page.slug}#${s.id}`)]));
  const labels = appTexts(appLocale(locale));

  pages.forEach((page, at) => {
    const source = english[at];
    if (!source) return;
    for (const link of page.links) {
      const target = link.startsWith("#") ? `${page.slug}${link}` : link;
      if (!targets.has(target)) add(page, `the link ${link} leads nowhere`);
    }
    const ids = page.sections.map((section) => section.id);
    for (const id of ids) if (ids.indexOf(id) !== ids.lastIndexOf(id)) add(page, `the id ${id} is there twice`);
    for (const image of page.images) {
      for (const file of [`${image}.webp`, `${image}-dark.webp`]) {
        if (!existsSync(join(ROOT, "images", appLocale(locale), file))) add(page, `the image ${file} does not exist`);
      }
    }
    if (locale === "en" || locale === "de") {
      for (const label of page.labels) if (!labels.has(label)) add(page, `the app has no button [[${label}]]`);
    }
    if (locale === "en") return;
    add(page, difference(ids.slice(1), source.sections.slice(1).map((section) => section.id)));
    if (ids.join() !== source.sections.map((section) => section.id).join()) add(page, "the sections have another order than in English");
    add(page, difference([...new Set(page.links)], [...new Set(source.links)]));
    if (locale !== "de") add(page, difference([...new Set(page.labels)], [...new Set(source.labels)]));
    if (locale !== "de" && page.slug === "errors") {
      const text = readFileSync(join(CONTENT, locale, "errors.md"), "utf8");
      for (const [, code] of text.matchAll(/^::error (\w+)$/gm)) add(page, `::error ${code} needs the meaning of the message: ::error ${code} | …`);
    }
    if (commands(page) !== commands(source)) add(page, "a code block differs from the English one in more than its comments");
    // Bold: a question of `setup.sh`, which speaks English and German.
    const raw = readFileSync(join(CONTENT, locale, `${page.slug}.md`), "utf8");
    const known = new Set(source.sections.flatMap((section) => section.text.split(/(?<=[.:?])\s+/)));
    for (const sentence of page.sections.flatMap((section) => section.text.split(/(?<=[.:?])\s+/))) {
      if (known.has(sentence) && /^[A-Z][a-z]* [a-z]/.test(sentence) && sentence.split(" ").length >= UNTRANSLATED_WORDS && !sentence.includes("/") && !sentence.includes("=") && !raw.includes(`**${sentence}`)) {
        add(page, `still in English: ${sentence.slice(0, 90)}`);
      }
    }
  });

  const { search, ...rest } = texts(locale);
  const inSentence = (text: string) => [...text.matchAll(/\]\(([^)]+)\)/g)].map((match) => match[1] ?? "");
  const ofStart = difference(inSentence(rest.ui.manifest), inSentence(texts("en").ui.manifest));
  if (ofStart !== "") problems.push(`locale.json: links of ui.manifest: ${ofStart}`);
  for (const target of inSentence(rest.ui.manifest)) if (!targets.has(target)) problems.push(`locale.json: the link ${target} in ui.manifest leads nowhere`);
  if (locale !== "en") {
    const { search: source, ...englishRest } = texts("en");
    compareTexts(rest, englishRest, "", problems);
    const asked = search.cases.map(([, target]) => target ?? "");
    const wanted = [...new Set(source.cases.map(([, target]) => target ?? ""))].filter((target) => !asked.includes(target));
    if (wanted.length > 0) problems.push(`locale.json: search.cases has no question for ${wanted.join(", ")}`);
  }
  for (const failure of failedSearches(locale, pages)) problems.push(`search: ${failure}`);
  return problems;
}

/** Questions of `search.cases` whose section is not among the first results. */
export function failedSearches(locale: string, pages: Page[]): string[] {
  const index = searchIndex(locale, pages);
  const search = createSearch(index);
  return texts(locale).search.cases.flatMap(([question = "", target = ""]) => {
    const [slug, id] = target.split("#");
    const found = search(question)
      .hits.slice(0, NEAR_TOP)
      .map(({ section }) => [index.pages[section.p]?.slug, section.i] as const);
    if (found.some(([page, anchor]) => page === slug && (id === undefined || id === anchor))) return [];
    return [`“${question}” should find ${target}, but finds ${found.map(([page, anchor]) => (anchor ? `${page}#${anchor}` : page)).join(", ") || "nothing"}`];
  });
}

function stamp(locale: string, slugs: readonly string[]): void {
  for (const slug of slugs) {
    const file = join(CONTENT, locale, `${slug}.md`);
    const text = readFileSync(file, "utf8").replace(/^source: .*\n/m, "");
    writeFileSync(file, text.replace(/\n---\n/, `\nsource: ${fingerprint(slug)}\n---\n`));
  }
}

if (import.meta.main) {
  const [first, ...others] = process.argv.slice(2);
  if (first === "--stamp") {
    const [locale, ...slugs] = others;
    if (!locale || locale === "en" || !LOCALES.includes(locale)) throw new Error("Which language? For example: --stamp it");
    stamp(locale, slugs.length > 0 ? slugs : SLUGS);
    console.log(`${locale}: stamped`);
  } else {
    let bad = false;
    for (const locale of first ? [first] : LOCALES) {
      const problems = problemsOf(locale);
      for (const problem of problems) console.log(`${locale}  ${problem}`);
      const old = locale === "en" || problems.some((problem) => problem.endsWith("is missing")) ? [] : readPages(locale).filter((page) => page.outdated);
      if (old.length > 0) console.log(`${locale}  older than the English page: ${old.map((page) => page.slug).join(", ")}`);
      bad ||= problems.length > 0;
      if (problems.length === 0) console.log(`${locale}  fine`);
    }
    process.exitCode = bad ? 1 : 0;
  }
}
