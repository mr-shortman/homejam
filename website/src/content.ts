/** Reads the pages of a language. The build and the tests use the same result. */
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { escapeHtml, render, type Rendered } from "./markdown.ts";
import { appLocale, CONTENT, REPO, ROOT, texts } from "./locale.ts";
import { CHAPTERS, type Chapter } from "./site.ts";
import { widget } from "./widgets.ts";

export interface Page extends Rendered {
  slug: string;
  chapter: Chapter;
  title: string;
  description: string;
  /** The English page changed after this one was translated. */
  outdated: boolean;
}

/** Tells versions of a page apart. A translation names the one it was made from as `source` in its head. */
export function fingerprint(slug: string): string {
  return createHash("sha256").update(readFileSync(join(CONTENT, "en", `${slug}.md`))).digest("hex").slice(0, 12);
}

/** Width and height of a WebP file. */
export function webpSize(file: string): [number, number] {
  const data = readFileSync(file);
  const kind = data.toString("latin1", 12, 16);
  if (kind === "VP8X") return [data.readUIntLE(24, 3) + 1, data.readUIntLE(27, 3) + 1];
  if (kind === "VP8L") {
    const bits = data.readUInt32LE(21);
    return [(bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1];
  }
  return [data.readUInt16LE(26) & 0x3fff, data.readUInt16LE(28) & 0x3fff];
}

/** The picture in both brightnesses; the CSS shows the one that fits. A hidden one is not loaded. */
export function imageTag(locale: string, name: string, alt: string, eager = false): string {
  // The app itself speaks two languages, so do its pictures.
  const language = appLocale(locale);
  return (["light", "dark"] as const)
    .map((theme) => {
      const file = `${name}${theme === "dark" ? "-dark" : ""}.webp`;
      const path = join(ROOT, "images", language, file);
      const [width, height] = existsSync(path) ? webpSize(path) : [1280, 800];
      return `<img class="in-${theme}" src="../images/${language}/${file}" width="${width}" height="${height}" alt="${escapeHtml(alt)}"${eager ? "" : ' loading="lazy"'} decoding="async">`;
    })
    .join("");
}

/** The messages of the web app: `code -> text`, read from its source so that they never differ. */
export function errorTexts(locale: string): Map<string, string> {
  const source = readFileSync(join(REPO, "frontend/src/i18n/errors.ts"), "utf8");
  const start = source.search(new RegExp(`^  ${appLocale(locale)}: \\{`, "m"));
  const block = source.slice(start, source.indexOf("\n  },", start));
  const found = block.matchAll(/^\s+(\w+):\s*"((?:[^"\\]|\\.)*)",/gm);
  return new Map([...found].map((match) => [match[1] ?? "", (match[2] ?? "").replace(/\\(.)/g, "$1")]));
}

export function readPage(locale: string, chapter: Chapter, slug: string, errors: Map<string, string>): Page {
  const file = join(CONTENT, locale, `${slug}.md`);
  const source = readFileSync(file, "utf8");
  const [, head = "", body = ""] = /^---\n([\s\S]*?)\n---\n([\s\S]*)$/.exec(source) ?? [];
  const field = (name: string) => new RegExp(`^${name}: (.+)$`, "m").exec(head)?.[1]?.trim() ?? "";
  const title = field("title");
  const description = field("description");
  if (!title || !description) throw new Error(`${file}: title or description is missing`);
  const local = texts(locale);
  const strings = local.ui;
  try {
    const rendered = render(body, {
      title,
      also: field("also").split(",").map((term) => term.trim()).filter(Boolean),
      errorText: (code) => {
        const text = errors.get(code);
        if (!text) throw new Error(`The app has no error ${code}`);
        return text;
      },
      widget: (name, argument) => widget(name, argument, local),
      image: (name, alt) => `<figure class="shot"><button type="button" data-zoom aria-label="${strings.enlarge}">${imageTag(locale, name, alt)}</button><figcaption>${escapeHtml(alt)}</figcaption></figure>`,
      calloutTitle: (kind) => (kind === "tip" ? strings.tip : kind === "warning" ? strings.warning : strings.note),
      copyLabel: strings.copy,
    });
    const outdated = locale !== "en" && field("source") !== fingerprint(slug);
    return { slug, chapter, title, description, outdated, ...rendered };
  } catch (error) {
    throw new Error(`${file}: ${(error as Error).message}`, { cause: error });
  }
}

export function readPages(locale: string): Page[] {
  const errors = errorTexts(locale);
  return CHAPTERS.flatMap((chapter) => chapter.pages.map((slug) => readPage(locale, chapter, slug, errors)));
}
