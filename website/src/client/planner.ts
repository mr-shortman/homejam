/** The planner of the page "What you need": turns a few answers into a list and the commands. */

import type en from "../../content/en/locale.json";

export type PlannerTexts = typeof en.planner;

export interface Answers {
  who: "try" | "own" | "all";
  proxy: "none" | "traefik" | "other";
  extras: string[];
}

export interface Plan {
  needs: string[];
  commands: string;
  /** Pages to read, with their anchor. */
  read: [string, string][];
}

const DOWNLOAD = "curl -fsSLO https://raw.githubusercontent.com/mr-shortman/homejam/main/setup.sh";

export function plan({ who, proxy, extras }: Answers, text: PlannerTexts): Plan {
  const has = (extra: string) => extras.includes(extra);
  const needs = [who === "try" ? text.any : text.linux];
  const read: [string, string][] = [["server.html", text.pages.server]];
  let access = "local";
  if (who === "own") {
    access = "tailscale";
    needs.push(text.tailscale);
    read.push(["access.html#tailscale", text.pages.access]);
  } else if (who === "all") {
    needs.push(text.domain);
    access = proxy === "none" ? "caddy" : proxy === "traefik" ? "traefik" : "";
    if (proxy === "none") needs.push(text.ports);
    if (proxy === "other") needs.push(text.route);
    read.push([`access.html#${proxy === "none" ? "domain" : proxy === "traefik" ? "traefik" : "proxy"}`, text.pages.access]);
  }

  const notes = [has("folders") ? text.more : "", has("disks") ? text.move : ""].filter(Boolean);
  const commands = [DOWNLOAD];
  for (const note of notes) commands.push(`# ${note}`);
  commands.push(access ? `ACCESS=${access} bash setup.sh server` : "bash setup.sh server");
  const later = [has("speakers") ? "./setup.sh bridge" : "", has("backup") ? "./setup.sh backup nightly" : ""].filter(Boolean);
  if (later.length > 0) commands.push("", `# ${text.here}`, ...later);
  if (has("sound")) commands.push("", `# ${text.pc}`, DOWNLOAD, "bash setup.sh analyzer");

  const pages = { speakers: "speakers.html", sound: "analyzer.html", folders: "folders.html", disks: "move.html#two-disks", backup: "backup.html#nightly" } as const;
  const names = { speakers: "speakers", sound: "analyzer", folders: "folders", disks: "move", backup: "backup" } as const;
  for (const extra of ["speakers", "sound", "folders", "disks", "backup"] as const) {
    if (!has(extra)) continue;
    needs.push(text[extra]);
    read.push([pages[extra], text.pages[names[extra]]]);
  }
  return { needs, commands: commands.join("\n"), read };
}
