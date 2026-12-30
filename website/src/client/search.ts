/**
 * The search of the website. It runs in the browser, on an index of all sections of one language.
 *
 * Every word of the question looks for words of the pages: the same one, another form of it, a synonym, a part of a longer
 * word, and with the typo rules of the app when nothing else fits. Sections are ranked by where the words stand
 * (heading and `::also` before text), how rare they are, and how much of the question they cover.
 */
import { fuzzyScorer } from "../../../frontend/src/lib/fuzzy.ts";

export interface IndexSection {
  /** Page in `pages`. */
  p: number;
  /** Id of the heading, empty for the beginning of the page. */
  i: string;
  t: string;
  /** Other words people use for it. */
  a: string[];
  x: string;
  /** HTML of its beginning. */
  h: string;
}

export interface IndexPage {
  slug: string;
  title: string;
  chapter: string;
}

export interface SearchIndex {
  stopWords: string[];
  synonyms: string[][];
  endings: string[];
  chapters: { id: string; title: string }[];
  pages: IndexPage[];
  sections: IndexSection[];
}

export interface Hit {
  section: IndexSection;
  score: number;
  /** Words of the pages that matched, for marking them. */
  words: string[];
}

export interface Answer {
  hits: Hit[];
  /** What was searched instead, when a word had to be corrected. */
  corrected: string | null;
}

const FIELD = { title: 9, also: 8, page: 4, text: 1 } as const;
const MATCH = { same: 1, stem: 0.9, prefix: 0.8, synonym: 0.6, inside: 0.45, typo: 0.6 } as const;
const PREFIX_LENGTH = 3;
const INSIDE_LENGTH = 4;
const WORST_SHARE = 0.16;

/** Letters that do not fall apart into a plain one and its accent. */
const PLAIN: Record<string, string> = { ß: "ss", ø: "o", ł: "l", đ: "d", æ: "ae", œ: "oe", ı: "i", ð: "d" };

export function words(text: string): string[] {
  return text
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[ßøłđæœıð]/g, (letter) => PLAIN[letter] ?? letter)
    .split(/[^\p{L}\p{N}]+/u)
    .filter((word) => word !== "");
}

/** Cuts off the usual ending of a word. Crude, but the same for the question and the pages. */
export function createStemmer(endings: readonly string[]): (word: string) => string {
  const sorted = endings.flatMap(words).sort((a, b) => b.length - a.length);
  return (word) => {
    if (word.length < 4) return word;
    const ending = sorted.find((end) => word.endsWith(end) && word.length - end.length >= 3);
    return ending ? word.slice(0, -ending.length) : word;
  };
}

interface Doc {
  section: IndexSection;
  length: number;
  /** Heading and other words as single phrases, for whole matches. */
  phrases: string[];
  joined: string;
}

/** How often a word stands where in a section. */
type Posting = Map<number, { title: number; also: number; page: number; text: number }>;

export function createSearch(index: SearchIndex): (question: string) => Answer {
  const stem = createStemmer(index.endings);
  const stopWords = new Set(index.stopWords.flatMap(words));
  const postings = new Map<string, Posting>();
  const stems = new Map<string, Set<string>>();

  const docs: Doc[] = index.sections.map((section, at) => {
    const add = (text: string, field: keyof typeof FIELD): number => {
      const found = words(text);
      for (const word of found) {
        let posting = postings.get(word);
        if (!posting) {
          posting = new Map();
          postings.set(word, posting);
          const root = stem(word);
          stems.set(root, (stems.get(root) ?? new Set()).add(word));
        }
        const count = posting.get(at) ?? { title: 0, also: 0, page: 0, text: 0 };
        count[field]++;
        posting.set(at, count);
      }
      return found.length;
    };
    add(section.t, "title");
    for (const term of section.a) add(term, "also");
    if (section.i !== "") add(index.pages[section.p]?.title ?? "", "page");
    const length = add(section.x, "text");
    return {
      section,
      length,
      phrases: [section.t, ...section.a].map((phrase) => words(phrase).join(" ")),
      joined: ` ${words(section.x).join(" ")} `,
    };
  });
  const average = docs.reduce((sum, doc) => sum + doc.length, 0) / Math.max(1, docs.length);
  const vocabulary = [...postings.keys()];

  const synonyms = new Map<string, Set<string>>();
  for (const group of index.synonyms) {
    const roots = group.flatMap((term) => words(term)).map(stem);
    for (const root of roots) {
      const others = synonyms.get(root) ?? new Set();
      for (const other of roots) if (other !== root) others.add(other);
      synonyms.set(root, others);
    }
  }

  /** Words of the pages that a word of the question may mean, with how sure that is. */
  function candidates(word: string, last: boolean): { found: Map<string, number>; typo: string | null } {
    const found = new Map<string, number>();
    const offer = (target: string, weight: number) => {
      if (postings.has(target)) found.set(target, Math.max(found.get(target) ?? 0, weight));
    };
    const root = stem(word);
    offer(word, MATCH.same);
    for (const target of stems.get(root) ?? []) offer(target, MATCH.stem);
    for (const other of synonyms.get(root) ?? []) for (const target of stems.get(other) ?? []) offer(target, MATCH.synonym);
    const sure = found.size > 0;
    if (word.length >= PREFIX_LENGTH) {
      for (const target of vocabulary) {
        if (target.startsWith(word)) offer(target, last || !sure ? MATCH.prefix : MATCH.inside);
        else if (word.length >= INSIDE_LENGTH && target.includes(word)) offer(target, MATCH.inside);
      }
    }
    if (found.size > 0) return { found, typo: null };

    // Two words in one, as German likes to write them.
    for (let cut = INSIDE_LENGTH; cut <= word.length - INSIDE_LENGTH; cut++) {
      const left = word.slice(0, cut);
      const right = word.slice(cut);
      const known = [left, left.replace(/s$/, "")].find((part) => stems.has(stem(part)));
      if (known && stems.has(stem(right))) {
        for (const part of [known, right]) for (const target of stems.get(stem(part)) ?? []) offer(target, MATCH.prefix);
        return { found, typo: null };
      }
    }

    const score = fuzzyScorer(word);
    let best = Infinity;
    let typo: string | null = null;
    const near: [string, number][] = [];
    // Synonyms count as well: they may be known here without standing on any page.
    for (const target of new Set([...vocabulary, ...synonyms.keys()])) {
      if (target.length < PREFIX_LENGTH || /\p{N}/u.test(target)) continue;
      const cost = score(target);
      if (cost === null) continue;
      near.push([target, cost]);
      const rank = cost + Math.abs(target.length - word.length) / 10 - Math.min(20, postings.get(target)?.size ?? 0) / 100;
      if (rank < best) {
        best = rank;
        typo = target;
      }
    }
    for (const [target, cost] of near) {
      if (cost > best + 1) continue;
      offer(target, MATCH.typo / (1 + cost / 4));
      if (target === typo) {
        for (const form of stems.get(stem(target)) ?? []) offer(form, MATCH.typo);
        for (const other of synonyms.get(stem(target)) ?? []) for (const form of stems.get(other) ?? []) offer(form, MATCH.typo * MATCH.synonym);
      }
    }
    return { found, typo };
  }

  return (question) => {
    const all = words(question);
    const meant = all.filter((word) => !stopWords.has(word));
    const asked = [...new Set(meant.length > 0 ? meant : all)];
    if (asked.length === 0) return { hits: [], corrected: null };

    const scores = new Map<number, { score: number; covered: number; words: Set<string> }>();
    const corrections = new Map<string, string>();
    let possible = 0;
    asked.forEach((word, position) => {
      const { found, typo } = candidates(word, position === asked.length - 1);
      if (typo !== null) corrections.set(word, typo);
      const perDoc = new Map<number, { value: number; words: string[] }>();
      for (const [target, weight] of found) {
        for (const [at, count] of postings.get(target) ?? []) {
          const norm = 0.6 + 0.4 * ((docs[at]?.length ?? 0) / average);
          const text = (2.2 * count.text) / (count.text + 1.2 * norm);
          const value =
            weight *
            (FIELD.text * text +
              FIELD.title * Math.min(1, count.title) +
              FIELD.also * Math.min(1, count.also) +
              FIELD.page * Math.min(1, count.page));
          const known = perDoc.get(at) ?? { value: 0, words: [] };
          known.value = Math.max(known.value, value);
          known.words.push(target);
          perDoc.set(at, known);
        }
      }
      const rarity = Math.log(1 + (docs.length - perDoc.size + 0.5) / (perDoc.size + 0.5));
      // A word nobody knows says that something is missing, but not how much.
      const importance = found.size === 0 ? 1 : 0.4 + rarity;
      possible += importance;
      for (const [at, { value, words: matched }] of perDoc) {
        const sum = scores.get(at) ?? { score: 0, covered: 0, words: new Set<string>() };
        sum.score += importance * value;
        sum.covered += importance;
        for (const target of matched) sum.words.add(target);
        scores.set(at, sum);
      }
    });

    const phrase = asked.map((word) => corrections.get(word) ?? word).join(" ");
    const whole = all.join(" ");
    const hits: Hit[] = [];
    for (const [at, { score, covered, words: matched }] of scores) {
      const doc = docs[at];
      if (!doc) continue;
      let total = score * (covered / possible) ** 2;
      if (doc.phrases.some((text) => text === phrase || text === whole)) total *= 1.7;
      else if (asked.length > 1 && doc.phrases.some((text) => text.includes(phrase) || text.includes(whole))) total *= 1.35;
      if (all.length > 1 && doc.joined.includes(` ${whole} `)) total *= 1.3;
      // The beginning of a page is the better entry when a section is not clearly meant.
      if (doc.section.i === "") total *= 1.08;
      hits.push({ section: doc.section, score: total, words: [...matched] });
    }
    hits.sort((a, b) => b.score - a.score);
    const least = (hits[0]?.score ?? 0) * WORST_SHARE;
    const corrected = corrections.size > 0 ? all.map((word) => corrections.get(word) ?? word).join(" ") : null;
    return { hits: hits.filter((hit) => hit.score >= least), corrected };
  };
}

/** The part of a text around the words that matched, with their places. */
export function excerpt(text: string, matched: readonly string[], length = 150): { text: string; mark: boolean }[] {
  const wanted = new Set(matched);
  const parts = [...text.matchAll(/[\p{L}\p{N}]+/gu)].map((match) => ({
    start: match.index,
    end: match.index + match[0].length,
    hit: wanted.has(words(match[0]).join("")),
  }));
  let from = 0;
  let best = 0;
  for (const part of parts) {
    if (!part.hit) continue;
    const inside = parts.filter((other) => other.hit && other.start >= part.start && other.end <= part.start + length).length;
    if (inside > best) {
      best = inside;
      from = Math.max(0, part.start - 30);
    }
  }
  if (from > 0) from = text.indexOf(" ", from) + 1 || from;
  let to = Math.min(text.length, from + length);
  if (to < text.length) to = Math.max(from, text.lastIndexOf(" ", to));
  const out: { text: string; mark: boolean }[] = [{ text: from > 0 ? "… " : "", mark: false }];
  let at = from;
  for (const part of parts) {
    if (!part.hit || part.start < from || part.end > to) continue;
    out.push({ text: text.slice(at, part.start), mark: false }, { text: text.slice(part.start, part.end), mark: true });
    at = part.end;
  }
  out.push({ text: text.slice(at, to) + (to < text.length ? " …" : ""), mark: false });
  return out.filter((part) => part.text !== "");
}
