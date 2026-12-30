import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { runInNewContext, Script } from "node:vm";
import { build } from "../src/build.ts";
import { problemsOf } from "../src/check.ts";
import { excerpt } from "../src/client/search.ts";
import { plan } from "../src/client/planner.ts";
import { readPages } from "../src/content.ts";
import { LOCALES, REPO, texts } from "../src/locale.ts";
import { render } from "../src/markdown.ts";
import { ANSWERS, SITE_URL, SLUGS } from "../src/site.ts";

for (const locale of LOCALES) {
  test(`${locale}: links, sections, button names and questions for the search`, () => {
    assert.deepEqual(problemsOf(locale), []);
    assert.equal(texts(locale).questions.length, ANSWERS.length);
  });
}

const english = readPages("en").map((page) => page.html).join("\n");

test("GitHub Pages opens the localized documentation under the project path", (t) => {
  const dist = mkdtempSync(join(tmpdir(), "homejam-pages-"));
  t.after(() => rmSync(dist, { recursive: true, force: true }));
  build(LOCALES, dist);
  const read = (file: string) => readFileSync(join(dist, file), "utf8");
  assert.doesNotThrow(() => new Script(read("docs/client.js")));
  for (const path of ["", "docs/"]) {
    const html = read(`${path}index.html`);
    const base = new URL(path, "https://mr-shortman.github.io/homejam/");
    const script = /<script>([\s\S]*?)<\/script>/.exec(html)?.[1];
    assert.ok(script);
    for (const [saved, browser, expected] of [["it", "de", "it"], ["", "de-AT", "de"], ["old", "xx", "en"]]) {
      let destination = "";
      runInNewContext(script, {
        localStorage: { getItem: () => saved },
        navigator: { languages: [browser] },
        location: { search: "?q=backup", hash: "#parts", replace: (target: string) => (destination = target) },
      });
      assert.equal(new URL(destination, base).href, `https://mr-shortman.github.io/homejam/docs/${expected}/overview.html?q=backup#parts`);
    }
    const fallback = /content="0;url=([^"]+)"/.exec(html)?.[1];
    assert.ok(fallback);
    assert.equal(new URL(fallback, base).pathname, "/homejam/docs/en/overview.html");
  }
  const sitemap = read("sitemap.xml");
  assert.ok(read("404.html").includes(`href="${SITE_URL}"`));
  for (const locale of LOCALES) {
    assert.ok(!existsSync(join(dist, locale)));
    assert.ok(!existsSync(join(dist, "docs", locale, "index.html")));
    const overview = read(`docs/${locale}/overview.html`);
    assert.ok(overview.includes('class="brand" href="overview.html"'));
    for (const answer of ANSWERS) {
      const [file, section] = answer.split("#");
      const page = read(`docs/${locale}/${file}`);
      if (section) assert.ok(page.includes(`id="${section}"`), answer);
    }
    for (const slug of SLUGS) {
      const file = `${locale}/${slug}.html`;
      const page = read(`docs/${file}`);
      const ids = [...page.matchAll(/\sid="([^"]+)"/g)].map((match) => match[1]);
      assert.equal(new Set(ids).size, ids.length, `Duplicate id in ${file}`);
      assert.ok(sitemap.includes(`<loc>${SITE_URL}${file}</loc>`));
      assert.ok(page.includes(`rel="canonical" href="${SITE_URL}${file}"`));
      for (const [, target] of page.matchAll(/(?:href|src)="([^"]+)"/g)) {
        if (!target || target.startsWith("#") || target.startsWith("https:")) continue;
        const url = new URL(target, new URL(file, "https://example.org/project/docs/"));
        assert.ok(url.pathname.startsWith("/project/docs/") && existsSync(join(dist, url.pathname.slice("/project/".length))), `${file} → ${target}`);
      }
    }
  }
});

test("every variable of the guides is on a page", () => {
  const variables = ["server.md", "speakers.md", "sound-search.md", "nodes.md"].flatMap((file) =>
    [...readFileSync(join(REPO, "docs", file), "utf8").matchAll(/^\| `[A-Z][A-Z0-9_]+`.*?(?=\|)/gm)].flatMap(([row]) => row.match(/[A-Z][A-Z0-9_]{3,}/g) ?? []),
  );
  assert.ok(variables.length > 40);
  assert.deepEqual(variables.filter((name) => !english.includes(name)), []);
});

test("every command of setup.sh is on a page", () => {
  const source = readFileSync(join(REPO, "setup.sh"), "utf8");
  const block = /^run\(\) \{[\s\S]*?^\}/m.exec(source)?.[0] ?? "";
  const names = [...block.matchAll(/^ {4}([a-z |-]+)\) /gm)].flatMap((match) => (match[1] ?? "").split(" | "));
  assert.ok(names.includes("backup"));
  const inside = new Set(["menu", "update-images"]);
  assert.deepEqual(names.filter((name) => !inside.has(name) && !new RegExp(`<code>(?:\\./setup\\.sh )?${name}\\b`).test(english)), []);
});

const context = {
  title: "Page",
  also: [],
  errorText: (code: string) => `Message of ${code}`,
  widget: (name: string) => `<${name}>`,
  image: (name: string) => `<img ${name}>`,
  calloutTitle: (kind: string) => kind,
  copyLabel: "Copy",
};

test("Markdown: inline marks", () => {
  const { html, links, labels } = render("**Bold** and *soft*, `a <b> *c*`, [[A → B]], [k:Shift+X], [text](page#id), 2 * 3 * 4", context);
  assert.match(html, /<strong>Bold<\/strong> and <em>soft<\/em>, <code>a &lt;b&gt; \*c\*<\/code>/);
  assert.match(html, /<a href="page.html#id">text<\/a>, 2 \* 3 \* 4/);
  assert.match(html, /<kbd>Shift<\/kbd> \+ <kbd>X<\/kbd>/);
  assert.deepEqual([links, labels], [["page#id"], ["A", "B"]]);
});

test("Markdown: code and lists inside of a list", () => {
  const { html } = render("1. One\n\n   ```sh\n   run   # why\n   ```\n\n2. Two\n   - a\n   - b\n\nAfter", context);
  assert.equal(html.match(/<ol/g)?.length, 1);
  assert.match(html, /<code>run<span class="comment"> *# why<\/span>|<code>run <*.*# why/);
  assert.match(html, /<ul><li>a<\/li><li>b<\/li><\/ul>/);
  assert.match(html, /<p>After<\/p>$/);
});

test("Markdown: sections collect their text for the search", () => {
  const { sections } = render("Intro\n\n## Title {#t}\n::also other, words\n\nText with `code`.\n\n::error lost | verloren\nHelp", context);
  assert.deepEqual(sections.map(({ id, title, also }) => [id, title, also]), [
    ["", "Page", []],
    ["t", "Title", ["other", "words"]],
    ["lost", "Message of lost", ["lost", "lost", "verloren"]],
  ]);
  assert.equal(sections[1]?.text.trim(), "Text with code.");
});

test("Markdown: what is wrong is not published", () => {
  assert.throws(() => render("## No id", context), /without an id/);
  assert.throws(() => render("```\nopen", context), /without an end/);
  assert.throws(() => render(":::tip\nopen", context), /without an end/);
});

test("an excerpt shows the words that were found", () => {
  const parts = excerpt(`${"filler ".repeat(40)}the Kötturinn sleeps here`, ["kotturinn"], 60);
  assert.deepEqual(parts.filter((part) => part.mark), [{ text: "Kötturinn", mark: true }]);
  assert.ok(parts[0]?.text.startsWith("…"));
});

test("the planner names the access and every extra", () => {
  const { planner } = texts("en");
  const everything = plan({ who: "all", proxy: "none", extras: ["speakers", "sound", "folders", "disks", "backup", "node"] }, planner);
  assert.match(everything.commands, /ACCESS=caddy bash setup\.sh server/);
  for (const command of ["bridge", "analyzer", "backup nightly", "node"]) assert.ok(everything.commands.includes(`setup.sh ${command}`));
  assert.equal(everything.needs.length, 9);
  assert.ok(everything.read.some(([href]) => href === "nodes.html#setup"));
  assert.doesNotMatch(plan({ who: "try", proxy: "none", extras: ["node"] }, planner).commands, /setup\.sh node/);
  assert.match(plan({ who: "own", proxy: "other", extras: [] }, planner).commands, /ACCESS=tailscale/);
  assert.match(plan({ who: "all", proxy: "other", extras: [] }, planner).commands, /\nbash setup\.sh server/);
});
