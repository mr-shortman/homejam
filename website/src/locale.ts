/** The texts around the pages: `content/<locale>/locale.json`. Every language has exactly the keys of the English one. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type en from "../content/en/locale.json";

export type LocaleTexts = Omit<typeof en, "search"> & { search: SearchTexts };

export interface SearchTexts {
  /** Words that say nothing about the topic of a question. */
  stopWords: string[];
  /** Each entry is one meaning, in the own language and in English. */
  synonyms: string[][];
  /** Endings that are cut off for comparing words. */
  endings: string[];
  /** Questions with the section that has to be among the first results, for the test. */
  cases: string[][];
}

export const ROOT = join(import.meta.dirname, "..");
export const REPO = join(ROOT, "..");
export const CONTENT = join(ROOT, "content");

/** A folder is a language. English comes first, it is the source of the others. */
export const LOCALES: readonly string[] = readdirSync(CONTENT).sort((a, b) => (a === "en" ? -1 : b === "en" ? 1 : a.localeCompare(b)));

const known = new Map<string, LocaleTexts>();

export function texts(locale: string): LocaleTexts {
  let found = known.get(locale);
  if (!found) {
    found = JSON.parse(readFileSync(join(CONTENT, locale, "locale.json"), "utf8")) as LocaleTexts;
    known.set(locale, found);
  }
  return found;
}

/** Name of a language in itself, for the menu. */
export function nameOf(locale: string): string {
  const name = new Intl.DisplayNames([locale], { type: "language" }).of(locale) ?? locale;
  return name.charAt(0).toLocaleUpperCase(locale) + name.slice(1);
}

/** The app itself speaks only these. Pages in other languages name its buttons in English. */
export function appLocale(locale: string): "en" | "de" {
  return locale === "de" ? "de" : "en";
}
