import type { VitePWAOptions } from "vite-plugin-pwa";

type RuntimeCaching = NonNullable<NonNullable<VitePWAOptions["workbox"]>["runtimeCaching"]>;

/**
 * In the offline mode the cache answers alone. The page says so by creating this cache (`offline/mode.ts`). The functions
 * here are copied into the service worker as text, so they can use nothing from outside of themselves. That includes what
 * the build puts there for newer syntax: no object spread.
 */
const noNetworkInOfflineMode = {
  requestWillFetch: async ({ request }: { request: Request }) => {
    if (await caches.has("bs-offline-mode")) throw new Error("offline mode");
    return request;
  },
};

/**
 * A download that is not in the cache lies in a folder the user chose (`offline/places.ts`, which owns the database read
 * here and notes in it which song a file is). Answers a range by itself: a file can be cut without reading all of it.
 */
export const downloadFolder = {
  cachedResponseWillBeUsed: async ({
    cachedResponse,
    request,
  }: {
    cachedResponse?: Response;
    request: Request;
  }): Promise<Response | undefined> => {
    if (cachedResponse) return cachedResponse;
    const name = decodeURIComponent(new URL(request.url).pathname.split("/").pop() ?? "");
    // The page asks whether this service worker knows names at all (`workerKnowsNames`).
    if (name === "names") return new Response("");
    const id = name.replace(/\.m4a$/, "");
    const types: Record<string, string> = { flac: "audio/flac", mp3: "audio/mpeg" };
    const read = (key: string) =>
      new Promise<unknown>((resolve) => {
        const opening = indexedDB.open("bs-offline-places", 1);
        opening.onupgradeneeded = () => opening.result.createObjectStore("places");
        opening.onerror = () => resolve(undefined);
        opening.onsuccess = () => {
          const database = opening.result;
          const reading = database.transaction("places").objectStore("places").get(key);
          reading.onsuccess = () => resolve(reading.result);
          reading.onerror = () => resolve(undefined);
          database.close();
        };
      });
    const places = ((await read("list")) ?? []) as ({ id: string; folder: FileSystemDirectoryHandle } | null)[];
    const names = ((await read("files")) ?? {}) as Record<string, Record<string, string>>;
    const files: [FileSystemDirectoryHandle, string][] = [];
    for (const place of places) {
      if (place === null) continue;
      const own = names[place.id] ?? {};
      for (const path of Object.keys(own)) if (own[path] === id) files.push([place.folder, path]);
      files.push([place.folder, name]);
    }
    for (const [root, path] of files) {
      let file: File;
      try {
        const parts = path.split("/");
        const folder = parts.length > 1 ? await root.getDirectoryHandle(parts[0]!) : root;
        file = await (await folder.getFileHandle(parts[parts.length - 1]!)).getFile();
      } catch {
        // Not in this one, or it cannot be read now.
        continue;
      }
      if (file.size === 0) continue;
      const type = types[path.split(".").pop() ?? ""] ?? "audio/mp4";
      const headers = new Headers({ "Content-Type": type, "Accept-Ranges": "bytes" });
      const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("range") ?? "");
      if (!range || (!range[1] && !range[2])) {
        headers.set("Content-Length", String(file.size));
        return new Response(file, { headers });
      }
      const start = range[1] ? Number(range[1]) : Math.max(0, file.size - Number(range[2]));
      const end = range[1] && range[2] ? Math.min(Number(range[2]), file.size - 1) : file.size - 1;
      if (start > end) {
        headers.set("Content-Range", `bytes */${file.size}`);
        return new Response(null, { status: 416, headers });
      }
      headers.set("Content-Length", String(end + 1 - start));
      headers.set("Content-Range", `bytes ${start}-${end}/${file.size}`);
      return new Response(file.slice(start, end + 1), { status: 206, headers });
    }
    return undefined;
  },
};

export const pwaCaching: RuntimeCaching = [
  {
    urlPattern: ({ url, sameOrigin }) => sameOrigin && url.pathname.startsWith("/offline/audio/"),
    handler: "CacheOnly",
    options: { cacheName: "bs-offline-audio", rangeRequests: true, plugins: [downloadFolder] },
  },
  {
    urlPattern: ({ url, sameOrigin }) => sameOrigin && /^\/api\/(covers\/|playlists\/\d+\/cover$)/.test(url.pathname),
    handler: "StaleWhileRevalidate",
    options: {
      cacheName: "bs-covers",
      expiration: { maxEntries: 3000 },
      plugins: [
        noNetworkInOfflineMode,
        {
          // Private covers are saved only with an explicit offline download (offline/files.ts).
          cacheWillUpdate: async ({ response }) =>
            response.status === 200 && !response.headers.get("Cache-Control")?.includes("no-store")
              ? response
              : null,
        },
      ],
    },
  },
  {
    urlPattern: ({ url, sameOrigin }) =>
      sameOrigin && /^\/api\/(auth\/me|auth\/status|home|playlists(\/\d+)?|likes)$/.test(url.pathname),
    handler: "NetworkFirst",
    options: {
      cacheName: "bs-api",
      networkTimeoutSeconds: 5,
      expiration: { maxEntries: 200 },
      plugins: [
        noNetworkInOfflineMode,
        {
          // A request on a dead connection would occupy it for minutes, long after the cache has answered.
          requestWillFetch: async ({ request }) => new Request(request, { signal: AbortSignal.timeout(20_000) }),
          fetchDidSucceed: async ({ response }) => {
            if ([502, 503, 504].includes(response.status)) throw new Error("server unavailable");
            return response;
          },
          // The network was too slow: the app fetches the data again later (lib/cachedAnswers.ts).
          cachedResponseWillBeUsed: async ({ cachedResponse }) => {
            if (!cachedResponse) return cachedResponse;
            const headers = new Headers(cachedResponse.headers);
            headers.set("X-BS-Cached", "1");
            return new Response(cachedResponse.body, {
              status: cachedResponse.status,
              statusText: cachedResponse.statusText,
              headers,
            });
          },
        },
      ],
    },
  },
  {
    // The page comes from the server when that answers soon: its header names the nodes that may send songs, and the one
    // in the cache still has the header from the day of its installation.
    urlPattern: ({ request, url, sameOrigin }) =>
      sameOrigin && request.mode === "navigate" && !url.pathname.startsWith("/api/"),
    handler: "NetworkFirst",
    options: {
      networkTimeoutSeconds: 3,
      plugins: [
        noNetworkInOfflineMode,
        {
          // The browser makes the next request for the same page wait for one on a dead connection.
          requestWillFetch: async ({ request }) => new Request(request, { signal: AbortSignal.timeout(10_000) }),
          fetchDidSucceed: async ({ response }) => {
            if (!response.ok) throw new Error("server unavailable");
            return response;
          },
          // Never the page of another version than the scripts in the cache.
          cacheWillUpdate: async () => null,
          cachedResponseWillBeUsed: async () => caches.match("/index.html", { ignoreSearch: true }),
        },
      ],
    },
  },
];
