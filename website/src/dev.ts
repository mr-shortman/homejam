/** Builds, serves and builds again after every change. A change of the generator itself needs a restart. */
import { spawnSync } from "node:child_process";
import { createReadStream, existsSync, statSync, watch } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";
import { DIST } from "./build.ts";
import { ROOT } from "./locale.ts";

const PORT = Number(process.env["PORT"] ?? 4321);
const TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css",
  ".js": "text/javascript",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".xml": "application/xml",
};

/** In a process of its own, so that it also sees changes of the TypeScript files. */
function build(): void {
  spawnSync(process.execPath, ["--disable-warning=ExperimentalWarning", join(ROOT, "src/build.ts")], { stdio: "inherit" });
}

build();
let timer: NodeJS.Timeout | undefined;
for (const folder of ["content", "src", "images"]) {
  watch(join(ROOT, folder), { recursive: true }, () => {
    clearTimeout(timer);
    timer = setTimeout(build, 100);
  });
}

createServer((request, response) => {
  const url = new URL(request.url ?? "/", "http://localhost");
  const path = normalize(decodeURIComponent(url.pathname));
  let file = join(DIST, path);
  if (existsSync(file) && statSync(file).isDirectory()) {
    if (!url.pathname.endsWith("/")) {
      response.writeHead(308, { Location: `${url.pathname}/${url.search}` }).end();
      return;
    }
    file = join(file, "index.html");
  }
  if (!file.startsWith(DIST) || !existsSync(file)) {
    response.writeHead(404, { "Content-Type": "text/html; charset=utf-8" });
    createReadStream(join(DIST, "404.html")).pipe(response);
    return;
  }
  response.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "text/plain", "Cache-Control": "no-store" });
  createReadStream(file).pipe(response);
}).listen(PORT, "127.0.0.1", () => console.log(`http://localhost:${PORT}/docs/`));
