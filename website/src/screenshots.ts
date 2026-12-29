/**
 * Takes the pictures of the app for the pages from the demo server with its invented music. One run is one language in one
 * brightness, each with a demo server of its own, because it plays, starts a radio and a party:
 *
 *   cd backend && FRONTEND_DIST=../frontend/dist PORT=8017 PUBLIC_URL=http://localhost:8017 uv run python ../ios/ci/demo_server.py /tmp/demo-docs
 *   cd website && CHROME=/usr/bin/chromium LANGUAGE=de THEME=dark pnpm screenshots        or only some: pnpm screenshots radio party
 *
 * Speaks to the browser directly, without a library.
 */
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { ROOT } from "./locale.ts";
import { COVERS } from "./site.ts";

const SERVER = process.env["SERVER"] ?? "http://localhost:8017";
const CHROME = process.env["CHROME"] ?? "chromium";
const PORT = Number(process.env["DEBUG_PORT"] ?? 9333);
const language = process.env["LANGUAGE"] === "de" ? "de" : "en";
const theme = process.env["THEME"] === "dark" ? "dark" : "light";
const only = process.argv.slice(2);
const wanted = (...names: string[]) => only.length === 0 || names.some((name) => only.includes(name));
const SIZE = { width: 1280, height: 800 };

const TEXT = {
  en: { edit: "Edit", radio: "Go to radio", options: "Track options", queue: "Queue", device: "This device", start: "Start a party", begin: "Start", play: "Play", player: "Open player" },
  de: { edit: "Bearbeiten", radio: "Zum Radio", options: "Titel-Optionen", queue: "Warteschlange", device: "Dieses Gerät", start: "Party starten", begin: "Starten", play: "Abspielen", player: "Player öffnen" },
};

const browser = spawn(CHROME, [
  "--headless",
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${mkdtempSync(join(tmpdir(), "homejam-shots-"))}`,
  "--autoplay-policy=no-user-gesture-required",
  "--force-prefers-reduced-motion",
  "--hide-scrollbars",
  "about:blank",
]);

async function connect(): Promise<WebSocket> {
  for (let attempt = 0; attempt < 50; attempt++) {
    try {
      const pages = (await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()) as { type: string; webSocketDebuggerUrl: string }[];
      const page = pages.find(({ type }) => type === "page");
      if (page) {
        const socket = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((resolve) => socket.addEventListener("open", resolve, { once: true }));
        return socket;
      }
    } catch {
      // Not started yet.
    }
    await sleep(200);
  }
  throw new Error("The browser does not answer");
}

try {
  const socket = await connect();
  let last = 0;
  const waiting = new Map<number, (result: Record<string, unknown>) => void>();
  socket.addEventListener("message", ({ data }) => {
    const { id, result, error } = JSON.parse(String(data)) as { id?: number; result?: Record<string, unknown>; error?: unknown };
    if (id === undefined) return;
    if (error) console.error(error);
    waiting.get(id)?.(result ?? {});
    waiting.delete(id);
  });
  const send = (method: string, params: object = {}) =>
    new Promise<Record<string, unknown>>((resolve) => {
      waiting.set(++last, resolve);
      socket.send(JSON.stringify({ id: last, method, params }));
    });
  const run = async (expression: string): Promise<unknown> => {
    const answer = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true });
    if (answer["exceptionDetails"]) throw new Error(`${expression}: ${JSON.stringify(answer["exceptionDetails"])}`);
    return (answer["result"] as { value?: unknown } | undefined)?.value;
  };
  const open = async (path: string) => {
    await send("Page.navigate", { url: SERVER + path });
    await sleep(1800);
  };
  /** Clicks the last visible button or link with this text or label. */
  const click = async (text: string, inside = "body") => {
    const found = await run(`(() => {
      const wanted = ${JSON.stringify(text)};
      const all = [...document.querySelectorAll(${JSON.stringify(inside)} + " :is(button, a, section, div, [role=button], [role=menuitem])")]
        .filter((node) => node.offsetParent !== null || getComputedStyle(node).position === "fixed")
        .filter((node) => [node.matches("button, a, [role=menuitem]") ? node.textContent.trim() : "", node.getAttribute("aria-label") ?? "", node.title].some((name) => name === wanted || name.startsWith(wanted + " ")));
      all[0]?.click();
      return all.length;
    })()`);
    if (!found) throw new Error(`No button “${text}” in ${inside}`);
    await sleep(900);
  };

  await send("Emulation.setDeviceMetricsOverride", { ...SIZE, deviceScaleFactor: 1.5, mobile: false });
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }] });
  await open("/login");
  await run(`fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: "demo", password: "demodemo" }) }).then((r) => { if (!r.ok) throw new Error("login " + r.status) })`);

  {
    const text = TEXT[language];
    const folder = join(ROOT, "images", language);
    mkdirSync(folder, { recursive: true });
    const shot = async (name: string) => {
      const { data } = await send("Page.captureScreenshot", { format: "webp", quality: 82 });
      writeFileSync(join(folder, `${name}${theme === "dark" ? "-dark" : ""}.webp`), Buffer.from(String(data), "base64"));
      console.log(`${language}/${theme}/${name}`);
    };
    await run(`localStorage.setItem("bs.locale", "${language}")`);

    if (wanted("playlist", "queue", "devices")) {
      await open("/playlists/1");
      await click(text.play, "main");
      await shot("playlist");
      await click(text.queue);
      await shot("queue");
      await click(text.queue);
      await click(text.device);
      await shot("devices");
    }
    if (wanted("home")) {
      await open("/");
      await shot("home");
    }
    // The start page of the website: the same moment on a computer and on a phone, once for every cover.
    if (wanted("stage")) {
      for (const { id, album } of COVERS) {
        await open(`/albums/${album}`);
        await click(text.play, "main");
        await open("/");
        await shot(`stage-${id}`);
        console.log(id, await run(`["--hue", "--tint"].map((name) => getComputedStyle(document.documentElement).getPropertyValue(name)).join(" ")`));
        await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1.6, mobile: true });
        await open("/");
        await click(text.player);
        await shot(`phone-${id}`);
        await send("Emulation.setDeviceMetricsOverride", { ...SIZE, deviceScaleFactor: 1.5, mobile: false });
      }
    }
    if (wanted("search")) {
      await open("/search?q=mira");
      await shot("search");
    }
    if (wanted("edit")) {
      await open("/playlists/2");
      await click(text.options, "main");
      await click(text.edit);
      await shot("edit");
    }
    if (wanted("admin")) {
      // The demo server has many users for its own tests.
      await run(`fetch("/api/users").then((r) => r.json()).then((users) => Promise.all(users.filter((user) => !["demo", "robin", "friend"].includes(user.username)).map((user) => fetch("/api/users/" + user.id, { method: "DELETE" }))))`);
      await open("/admin");
      await shot("admin");
    }
    if (wanted("radio")) {
      await open("/playlists/1");
      await click(text.options, "main");
      await click(text.radio);
      await sleep(5000);
      await run(`[...document.querySelectorAll('a[href^="/radio/"]')][0]?.click()`);
      await sleep(1500);
      // The invented downloads have test pictures as covers: make soft colors of them.
      await run(`[...document.querySelectorAll('main li img, main tr img')].slice(1).forEach((image, at) => (image.style.filter = "blur(9px) saturate(0.7) hue-rotate(" + at * 47 + "deg)"))`);
      await shot("radio");
    }
    if (wanted("party")) {
      await open("/playlists/2");
      await click(text.play, "main");
      await click(text.device);
      await click(text.start);
      await click(text.begin);
      await sleep(1500);
      await shot("party");
      await run(`fetch("/api/party", { method: "DELETE" }).then((r) => r.status)`);
    }
  }
  socket.close();
} finally {
  browser.kill();
}
