/** The start page. */
import { imageTag, type Page } from "./content.ts";
import { LOGO } from "./drawings.ts";
import { firstPage, footer, frame, ICONS, pageLinks } from "./layout.ts";
import { appLocale, texts } from "./locale.ts";
import { escapeHtml } from "./markdown.ts";
import { ANSWERS, AREAS, COVERS, SCENE_SONG } from "./site.ts";

const COMMANDS = ["curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh", "bash setup.sh"];

/** What `setup.sh` says, word for word; a test compares it. It speaks the two languages of the app. */
export const SETUP_DIALOG = {
  en: {
    ways: [
      "Only try it out, on this computer (http://localhost)",
      "With Tailscale: all my devices, nobody else. No domain, no open ports",
      "With an own domain on the internet, certificates by themselves (Caddy)",
      "The same with Traefik",
      "With my own proxy in Docker",
      "With my own proxy on this computer, without Docker",
    ],
    reach: "How do you want to reach Homejam?",
    choice: "Choice",
    account: "First account",
    admin: "Create the admin account here? Otherwise you get a link for the browser.",
    hint: "Y/n",
    yes: "y",
    done: "Done",
    address: "Homejam is at ",
    addressEnd: "",
  },
  de: {
    ways: [
      "Nur ausprobieren, auf diesem Rechner (http://localhost)",
      "Mit Tailscale: alle meine Geräte, sonst niemand. Ohne Domain und offene Ports",
      "Mit eigener Domain im Internet, Zertifikate von selbst (Caddy)",
      "Dasselbe mit Traefik",
      "Mit meinem eigenen Proxy in Docker",
      "Mit meinem eigenen Proxy auf diesem Rechner, ohne Docker",
    ],
    reach: "Wie willst du Homejam erreichen?",
    choice: "Auswahl",
    account: "Erstes Konto",
    admin: "Das Admin-Konto gleich hier anlegen? Sonst bekommst du einen Link für den Browser.",
    hint: "J/n",
    yes: "j",
    done: "Fertig",
    address: "Homejam ist unter ",
    addressEnd: " erreichbar",
  },
} as const;

/** A headline of several lines, each one further in than the one before. */
function headline(text: string): string {
  return text
    .split("\n")
    .map((line) => `<span>${escapeHtml(line)}</span>`)
    .join(" ");
}

/** A record sleeve. The record looks out of the one that plays. */
function sleeve({ title, colors }: (typeof COVERS)[number]): string {
  return `<i class="disc"></i><span class="art" style="background:linear-gradient(135deg,${colors[0]},${colors[1]})"><b>${title}</b></span>`;
}

/** The app on a computer and a phone. The pictures of the other covers load when somebody wants to see them. */
function stage(locale: string): string {
  const s = texts(locale).ui;
  const first = COVERS[0];
  const covers = COVERS.map(
    (cover, at) =>
      `<div class="drift at-${at}"><button type="button" class="sleeve" data-cover="${cover.id}" data-hue="${cover.hue}" data-tint="${cover.tint}" aria-pressed="${at === 0}" aria-label="${cover.title}">${sleeve(cover)}</button></div>`,
  );
  return `<div class="stage" data-stage="${first.id}">
    <div class="window">${imageTag(locale, `stage-${first.id}`, s.stageAlt, true)}</div>
    <div class="phone">${imageTag(locale, `phone-${first.id}`, "", true)}</div>
    <div role="group" aria-label="${s.stage}">${covers.join("")}</div>
  </div>`;
}

function terminal(locale: string): string {
  const text = SETUP_DIALOG[appLocale(locale)];
  const lines = [
    "",
    "<b>Server</b>",
    text.reach,
    ...text.ways.map((way, at) => `   ${at + 1}) ${way}`),
    `${text.choice} [1]: <em>2</em>`,
    "",
    `<b>${text.account}</b>`,
    `${text.admin} [${text.hint}] <em>${text.yes}</em>`,
    "",
    `<b>${text.done}</b>`,
    `${text.address}<em>https://musicbox.tail4f2c.ts.net</em>${text.addressEnd}`,
  ];
  const typed = COMMANDS.map((command, at) => `<span class="typed" style="--n:${at * 5}">${command}</span>`).join("\n");
  const output = lines.map((line, at) => `<span class="line" style="--n:${at + 10}">${line || " "}</span>`).join("");
  return `<figure class="terminal" data-terminal><button type="button" class="copy" data-copy>${texts(locale).ui.copy}</button><pre tabindex="0"><code>${typed}</code><samp>${output}</samp></pre></figure>`;
}

/** The way of a song. `client/start.ts` counts the steps while somebody scrolls. */
function scene(locale: string): string {
  const text = texts(locale).scene;
  const icons = [ICONS.search, ICONS.disk, ICONS.waves, ICONS.speaker];
  const card = (at: number, name: string) => {
    const [title = "", line = ""] = text.steps[at] ?? [];
    return `<div class="card ${name}" data-at="${at + 2}">${icons[at] ? `<i>${icons[at]}</i>` : ""}<p><b>${escapeHtml(title)}</b>${escapeHtml(line)}</p></div>`;
  };
  return `<section class="scene" data-scene><div class="scene-inner">
  <h2 class="big">${headline(text.title)}</h2>
  <div class="ways">
    <h3 class="row-1">${escapeHtml(text.phone)}</h3><h3 class="row-2">${escapeHtml(text.server)}</h3><h3 class="row-3">${escapeHtml(text.room)}</h3>
    <div class="player">
      <span class="cover"></span><p><b>${SCENE_SONG.title}</b>${SCENE_SONG.artist}</p>
      <span class="device">${ICONS.speaker}${escapeHtml(text.device)}</span><span class="go">${ICONS.play}</span>
    </div>
    ${card(0, "finds")}${card(1, "keeps")}${card(2, "streams")}${card(3, "bridge")}
    <span class="back" data-at="6"></span>${card(4, "playing")}
  </div>
  <p class="more"><a href="overview.html#parts">${escapeHtml(text.more)}${ICONS.next}</a></p>
</div></section>`;
}

/** Links stand out of the sentence, so that it can be read or used. */
function manifest(locale: string): string {
  const text = escapeHtml(texts(locale).ui.manifest);
  return `<section class="manifest"><p>${text.replace(/\[([^\]]+)\]\(([a-z-]+)\)/g, '<a href="$2.html">$1</a>')}</p></section>`;
}

export function homePage(locale: string, pages: Page[]): string {
  const { ui: s, areas, chapters, questions } = texts(locale);
  const examples = s.examples.map((text) => `<li><button type="button" data-ask="${escapeHtml(text)}">${escapeHtml(text)}</button></li>`).join("");
  const index = AREAS.map((area) => {
    const single = area.chapters.length === 1;
    const groups = area.chapters.map(
      (chapter) => `<div>${single ? "" : `<h4>${escapeHtml(chapters[chapter.id])}</h4>`}<ul>${pageLinks(chapter.pages, pages)}</ul></div>`,
    );
    return `<section class="area${single ? " single" : ""}" id="${area.id}"><header><h3><a href="${firstPage(area)}">${escapeHtml(areas[area.id].title)}${ICONS.next}</a></h3><p>${escapeHtml(areas[area.id].text)}</p></header><div class="groups">${groups.join("")}</div></section>`;
  }).join("");
  const answers = questions.map((question, at) => {
    const [slug = "", id = ""] = (ANSWERS[at] ?? "").replace(".html", "").split("#");
    const page = pages.find((other) => other.slug === slug);
    const section = page?.sections.find((other) => other.id === id);
    // The beginning of a page is often only a picture: then its first section answers.
    const preview = section?.preview || page?.sections.find((other) => other.preview !== "")?.preview || "";
    return `<details name="answers"><summary>${escapeHtml(question)}</summary><div class="prose">${preview}<p><a href="${ANSWERS[at]}">${s.answerMore}</a></p></div></details>`;
  });
  // The first half of the sentence says what it is, the second one what this website adds.
  const [promise = "", ...rest] = s.tagline.split(", ");
  const actions = `<p class="actions"><a class="button" href="server.html">${s.startMore}</a><a class="button quiet" href="plan.html#planner">${s.startPlan}</a></p>`;
  const body = `<main id="content">
<section class="hero">
  <div class="hero-text">
    <h1>${escapeHtml(promise)}, <span>${escapeHtml(rest.join(", "))}</span></h1>
    <p>${escapeHtml(s.intro)}</p>
    <button type="button" class="ask" data-search>${ICONS.search}<span>${s.searchPlaceholder}</span><kbd>/</kbd></button>
    <ul class="examples" aria-label="${s.try}">${examples}</ul>
    <p class="hint">${s.stage}</p>
  </div>
  ${stage(locale)}
</section>
${manifest(locale)}
<section class="start">
  <h2 class="big">${headline(s.startTitle)}</h2>
  <p>${s.startText}</p>
  ${terminal(locale)}
  ${actions}
</section>
${scene(locale)}
<section class="index"><h2 class="big">${headline(s.areas)}</h2>${index}</section>
<section class="often"><h2 class="big">${s.questions}</h2><div>${answers.join("")}</div></section>
<section class="closing">
  <h2 class="big">${headline(s.closing)}</h2>
  ${actions}
  <div class="pile" aria-hidden="true">${COVERS.map((cover) => `<div class="sleeve">${sleeve(cover)}</div>`).join("")}<div class="sleeve mark">${LOGO}</div></div>
</section>
</main>
${footer(locale)}`;
  return frame({ locale, file: "index.html", title: s.name, description: s.description, area: null, body, kind: "home" });
}
