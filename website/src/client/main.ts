/** Everything that moves: search, planner, tabs, copying and appearance. */
import type en from "../../content/en/locale.json";
import { plan, type Answers } from "./planner.ts";
import { createSearch, excerpt, type Answer, type Hit, type SearchIndex } from "./search.ts";
import { startPage } from "./start.ts";

declare global {
  interface Window {
    homejamDocs?: SearchIndex;
    /** From `texts.js` next to the page. */
    homejamTexts: Pick<typeof en, "client" | "planner">;
  }
}

const locale = document.documentElement.lang;
const { client: texts, planner: plannerTexts } = window.homejamTexts;
const MAX_HITS = 24;
const PER_PAGE = 3;
const RECENT = 5;

const $ = <E extends Element = HTMLElement>(selector: string, root: ParentNode = document) => root.querySelector<E>(selector);
const $$ = <E extends Element = HTMLElement>(selector: string, root: ParentNode = document) => [...root.querySelectorAll<E>(selector)];

function stored(key: string): string | null {
  try {
    return localStorage.getItem(`hj-docs-${key}`);
  } catch {
    return null;
  }
}

function store(key: string, value: string): void {
  try {
    localStorage.setItem(`hj-docs-${key}`, value);
  } catch {
    // Without storage it only counts for this page.
  }
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", className = ""): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// ------------------------------------------------------------------------------------------------------------- page

const root = document.documentElement;

/** Light and dark. Back at the one of the system, the page follows the system again. */
$("[data-theme-toggle]")?.addEventListener("click", () => {
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const theme = (root.dataset["theme"] || system) === "dark" ? "light" : "dark";
  if (theme === system) delete root.dataset["theme"];
  else root.dataset["theme"] = theme;
  store("theme", theme === system ? "" : theme);
});

for (const link of $$<HTMLAnchorElement>("[data-lang]")) {
  link.addEventListener("click", () => {
    store("language", link.dataset["lang"] ?? "");
    // The sections have the same ids in all languages.
    link.hash = location.hash;
  });
}

const menus = $$<HTMLDetailsElement>(".pop");
document.addEventListener("click", (event) => {
  for (const menu of menus) if (menu.open && !menu.contains(event.target as Node)) menu.open = false;
});
for (const menu of menus) {
  menu.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    menu.open = false;
    $("summary", menu)?.focus();
  });
}

// ------------------------------------------------------------------------------------------------------- start page

if (document.body.classList.contains("home")) startPage((color) => store("color", color));

// ----------------------------------------------------------------------------------------------------------- menus

const menuButton = $("[data-menu]");
function toggleMenu(open: boolean): void {
  document.body.classList.toggle("menu-open", open);
  menuButton?.setAttribute("aria-expanded", String(open));
}
menuButton?.addEventListener("click", () => toggleMenu(!document.body.classList.contains("menu-open")));

document.addEventListener("click", (event) => {
  const button = (event.target as Element).closest<HTMLElement>("[data-copy]");
  if (!button) return;
  const code = button.parentElement?.querySelector("code");
  if (!code) return;
  const label = button.textContent ?? "";
  void copyText(code).then((done) => {
    if (!done) return;
    button.textContent = texts.copied;
    setTimeout(() => (button.textContent = label === texts.copied ? texts.copy : label), 1600);
  });
});

async function copyText(node: Element): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(node.textContent ?? "");
    return true;
  } catch {
    // Not allowed here: select it, the keyboard does the rest.
    getSelection()?.selectAllChildren(node);
    return false;
  }
}

for (const tabs of $$(".tabs")) {
  tabs.classList.add("ready");
  const buttons = $$<HTMLButtonElement>("[role=tab]", tabs);
  const select = (chosen: HTMLButtonElement, focus = false) => {
    for (const button of buttons) {
      const active = button === chosen;
      button.setAttribute("aria-selected", String(active));
      button.tabIndex = active ? 0 : -1;
      const panel = document.getElementById(button.getAttribute("aria-controls") ?? "");
      if (panel) panel.hidden = !active;
    }
    if (focus) chosen.focus();
  };
  buttons.forEach((button, index) => {
    button.addEventListener("click", () => select(button));
    button.addEventListener("keydown", (event) => {
      const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
      const next = buttons[(index + step + buttons.length) % buttons.length];
      if (step !== 0 && next) select(next, true);
    });
  });
  if (buttons[0]) select(buttons[0]);
}

const tocLinks = $$<HTMLAnchorElement>(".toc li a");
if (tocLinks.length > 0) {
  const headings = tocLinks.map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))));
  const update = () => {
    let current = headings.findLastIndex((heading) => heading !== null && heading.getBoundingClientRect().top < innerHeight * 0.3);
    if (scrollY + innerHeight >= root.scrollHeight - 4) current = headings.length - 1;
    tocLinks.forEach((link, index) => (index === current ? link.setAttribute("aria-current", "true") : link.removeAttribute("aria-current")));
  };
  addEventListener("scroll", update, { passive: true });
  addEventListener("resize", update);
  update();
}

// The side keeps the present page in view.
$(".side [aria-current=page]")?.scrollIntoView({ block: "nearest" });

const zoom = $<HTMLDialogElement>("#zoom");
for (const button of $$("[data-zoom]")) {
  button.addEventListener("click", () => {
    const place = zoom && $("div", zoom);
    if (!zoom || !place) return;
    place.replaceChildren(...$$("img", button).map((image) => image.cloneNode()));
    zoom.showModal();
  });
}
zoom?.addEventListener("click", () => zoom.close());

/** A link into a closed box opens it. */
function openTarget(): void {
  const target = location.hash.length > 1 ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
  for (let box = target?.closest("details"); box; box = box.parentElement?.closest("details") ?? null) box.open = true;
}
addEventListener("hashchange", openTarget);
openTarget();

// ---------------------------------------------------------------------------------------------------------- planner

const planner = $<HTMLFormElement>("[data-planner]");
if (planner) {
  const output = $("[data-plan]", planner);
  const update = () => {
    const data = new FormData(planner);
    const answers = { who: data.get("who"), proxy: data.get("proxy"), extras: data.getAll("extras") } as Answers;
    const proxy = $<HTMLElement>("[data-group=proxy]", planner);
    if (proxy) proxy.hidden = answers.who !== "all";
    if (!output) return;
    const { needs, commands, read } = plan(answers, plannerTexts);
    const list = element("ul");
    for (const need of needs) list.append(element("li", need));
    const code = element("figure", "", "code");
    const pre = element("pre");
    pre.tabIndex = 0;
    pre.append(element("code", commands));
    const copy = element("button", texts.copy, "copy");
    copy.type = "button";
    copy.dataset["copy"] = "";
    code.append(pre, copy);
    const links = element("p", `${texts.read}: `);
    read.forEach(([href, title], index) => {
      if (index > 0) links.append(" · ");
      const link = element("a", title);
      link.href = href;
      links.append(link);
    });
    output.replaceChildren(element("h4", texts.need), list, element("h4", texts.type), code, links);
  };
  planner.addEventListener("change", update);
  planner.addEventListener("submit", (event) => event.preventDefault());
  update();
}

// ----------------------------------------------------------------------------------------------------------- search

const dialog = $<HTMLDialogElement>("#search");
const input = $<HTMLInputElement>("#search-input");
if (dialog && input) setUpSearch(dialog, input);

function setUpSearch(dialog: HTMLDialogElement, input: HTMLInputElement): void {
  const results = $<HTMLUListElement>("[data-results]", dialog);
  const chips = $("[data-chips]", dialog);
  const note = $("[data-note]", dialog);
  const start = $("[data-start]", dialog);
  const recent = $("[data-recent]", dialog);
  const preview = $("[data-preview]", dialog);
  if (!results || !chips || !note || !start || !recent || !preview) return;

  let search: ((question: string) => Answer) | null = null;
  let index: SearchIndex | null = null;
  let shown: Hit[] = [];
  let selected = 0;
  let chapter = "";

  /** The index is a script, because pages from the disk may not fetch. It loads with the first use. */
  let loading: Promise<void> | null = null;
  function load(): Promise<void> {
    loading ??= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "search-index.js";
      script.onload = () => {
        index = window.homejamDocs ?? null;
        if (index) search = createSearch(index);
        resolve();
      };
      script.onerror = () => {
        loading = null;
        reject(new Error("search-index.js"));
      };
      document.head.append(script);
    });
    return loading;
  }

  const hrefOf = (hit: Hit) => `${index?.pages[hit.section.p]?.slug}.html${hit.section.i ? `#${hit.section.i}` : ""}`;

  function open(question?: string): void {
    toggleMenu(false);
    if (!dialog.open) dialog.showModal();
    if (question !== undefined) input.value = question;
    input.focus();
    input.select();
    void load().then(update);
    showRecent();
  }

  function recentSearches(): string[] {
    return (stored(`recent-${locale}`) ?? "").split("\n").filter(Boolean);
  }

  function remember(): void {
    const question = input.value.trim();
    if (question.length < 3) return;
    store(`recent-${locale}`, [question, ...recentSearches().filter((other) => other !== question)].slice(0, RECENT).join("\n"));
  }

  function showRecent(): void {
    const list = $("ul", recent as HTMLElement);
    const questions = recentSearches();
    (recent as HTMLElement).hidden = questions.length === 0;
    list?.replaceChildren(
      ...questions.map((question) => {
        const item = element("li");
        const button = element("button", question);
        button.type = "button";
        button.addEventListener("click", () => open(question));
        item.append(button);
        return item;
      }),
    );
  }

  function update(): void {
    const question = input.value.trim();
    const empty = question === "";
    if (!search || !index) return;
    const { hits, corrected } = search(question);
    const chapters = new Map<string, number>();
    const perPage = new Map<number, number>();
    const kept = hits.filter((hit) => {
      const count = (perPage.get(hit.section.p) ?? 0) + 1;
      perPage.set(hit.section.p, count);
      return count <= PER_PAGE;
    });
    for (const hit of kept.slice(0, MAX_HITS)) {
      const id = index.pages[hit.section.p]?.chapter ?? "";
      chapters.set(id, (chapters.get(id) ?? 0) + 1);
    }
    if (!chapters.has(chapter)) chapter = "";
    shown = kept.slice(0, MAX_HITS).filter((hit) => chapter === "" || index?.pages[hit.section.p]?.chapter === chapter);
    selected = 0;
    start!.hidden = shown.length > 0;
    note!.textContent = empty ? "" : shown.length === 0 ? texts.none.replace("{q}", question) : corrected ? texts.corrected.replace("{q}", corrected) : "";
    drawChips(chapters);
    results!.replaceChildren(...shown.map(row));
    mark();
  }

  function drawChips(counts: Map<string, number>): void {
    chips!.hidden = counts.size < 2;
    const chip = (id: string, title: string) => {
      const button = element("button", title);
      button.type = "button";
      button.setAttribute("aria-pressed", String(id === chapter));
      button.addEventListener("click", () => {
        chapter = id;
        update();
        input.focus();
      });
      return button;
    };
    const present = index?.chapters.filter(({ id }) => counts.has(id)) ?? [];
    chips!.replaceChildren(chip("", texts.all), ...present.map(({ id, title }) => chip(id, title)));
  }

  function row(hit: Hit, at: number): HTMLLIElement {
    const page = index?.pages[hit.section.p];
    const item = element("li");
    item.setAttribute("role", "option");
    item.id = `hit-${at}`;
    const link = element("a");
    link.href = hrefOf(hit);
    link.tabIndex = -1;
    const title = element("strong");
    title.append(...marked(hit.section.t, hit.words, 200));
    const text = element("span");
    text.append(...marked(hit.section.x, hit.words, 110));
    if (hit.section.i !== "") link.append(element("small", page?.title ?? ""));
    link.append(title, text);
    link.addEventListener("click", () => {
      remember();
      dialog.close();
    });
    item.addEventListener("pointermove", () => {
      if (selected === at) return;
      selected = at;
      mark(false);
    });
    item.append(link);
    return item;
  }

  function marked(text: string, words: string[], length: number): Node[] {
    return excerpt(text, words, length).map((part) => (part.mark ? element("mark", part.text) : document.createTextNode(part.text)));
  }

  /** Shows which result is chosen, and the beginning of its section. */
  function mark(scroll = true): void {
    [...results!.children].forEach((item, at) => {
      item.setAttribute("aria-selected", String(at === selected));
      if (at === selected && scroll) item.scrollIntoView({ block: "nearest" });
    });
    const hit = shown[selected];
    preview!.hidden = !hit;
    if (!hit) {
      input.removeAttribute("aria-activedescendant");
      return;
    }
    input.setAttribute("aria-activedescendant", `hit-${selected}`);
    const heading = element("h3", hit.section.t);
    const body = element("div");
    // Written by the build from the content of this website.
    body.innerHTML = hit.section.h;
    const link = element("a", texts.open, "button");
    link.href = hrefOf(hit);
    preview!.replaceChildren(heading, body, link);
    preview!.scrollTop = 0;
  }

  for (const button of $$("[data-search]")) button.addEventListener("click", () => open());
  for (const button of $$("[data-ask]")) button.addEventListener("click", () => open(button.dataset["ask"]));
  $("[data-close]", dialog)?.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    const link = (event.target as Element).closest("a");
    if (event.target === dialog || link) dialog.close();
    if (link) remember();
  });
  input.addEventListener("input", () => {
    if (input.value.trim() === "") showRecent();
    update();
  });
  input.form?.addEventListener("submit", (event) => {
    event.preventDefault();
    const hit = shown[selected];
    if (!hit) return;
    remember();
    dialog.close();
    location.href = hrefOf(hit);
  });
  input.addEventListener("keydown", (event) => {
    const step = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    if (step === 0 || shown.length === 0) return;
    event.preventDefault();
    selected = (selected + step + shown.length) % shown.length;
    mark();
  });
  document.addEventListener("keydown", (event) => {
    const target = event.target as HTMLElement;
    const typing = target.closest("input, textarea, select") !== null || target.isContentEditable;
    const slash = event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey;
    if (slash || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k")) {
      event.preventDefault();
      open();
    }
  });
  const question = new URLSearchParams(location.search).get("q");
  if (question) open(question);
}
