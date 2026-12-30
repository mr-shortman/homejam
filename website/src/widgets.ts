/** The parts of a page that Markdown cannot do: `::name argument` in the content. */
import { partsDiagram, songWay } from "./drawings.ts";
import { escapeHtml } from "./markdown.ts";
import type { LocaleTexts } from "./locale.ts";

type Strings = LocaleTexts["ui"];

const APPS = ["web", "desktop", "android", "iphone"] as const;

function apps(names: string[], strings: Strings): string {
  for (const name of names) if (!APPS.some((app) => app === name)) throw new Error(`Unknown app: ${name}`);
  const items = APPS.filter((app) => names.includes(app)).map((app) => `<li>${strings[`app_${app}`]}</li>`);
  return `<div class="apps"><span>${strings.appsLabel}</span><ul>${items.join("")}</ul></div>`;
}

function choices(type: "radio" | "checkbox", name: string, title: string, options: [string, string][]): string {
  const inputs = options.map(
    ([value, label], index) =>
      `<label><input type="${type}" name="${name}" value="${value}"${type === "radio" && index === 0 ? " checked" : ""}><span>${escapeHtml(label)}</span></label>`,
  );
  return `<fieldset data-group="${name}"><legend>${escapeHtml(title)}</legend>${inputs.join("")}</fieldset>`;
}

/** Filled by `client/planner.ts`. */
function planner(s: Strings): string {
  return `<form class="planner" data-planner>
  <p class="planner-title">${s.planTitle}</p>
  ${choices("radio", "who", s.planWho, [["own", s.planOwn], ["all", s.planAll], ["try", s.planTry]])}
  ${choices("radio", "proxy", s.planProxy, [["none", s.planNone], ["traefik", s.planTraefik], ["other", s.planOther]])}
  ${choices("checkbox", "extras", s.planExtras, [
    ["speakers", s.planSpeakers],
    ["sound", s.planSound],
    ["folders", s.planFolders],
    ["disks", s.planDisks],
    ["backup", s.planBackup],
    ["node", s.planNode],
  ])}
  <div class="plan" aria-live="polite" data-plan></div>
</form>`;
}

export function widget(name: string, argument: string, texts: LocaleTexts): string {
  switch (name) {
    case "apps":
      return apps(argument.split(",").map((app) => app.trim()), texts.ui);
    case "diagram":
      return partsDiagram(texts.diagram);
    case "songway":
      return songWay(texts.songWay);
    case "planner":
      return planner(texts.ui);
    default:
      throw new Error(`Unknown directive ::${name}`);
  }
}
