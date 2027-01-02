import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import { ApiError, api } from "../lib/api";
import type { ExchangeImport, ExchangePreview, Playlist } from "../lib/types";
import { mockFetch, renderWithProviders } from "../test/render";
import { ExchangeSection } from "./ExchangeSection";
import { useExchangeUpload } from "./upload";

const PREVIEW: ExchangePreview = {
  lists: [
    { index: 0, name: "Party", songs: 5, target: "Party", ways: { known: 3, search: 2 } },
    { index: 1, name: "Chill", songs: 1, target: null, ways: { load: 1 } },
  ],
  likes: 4,
  likes_ways: { search: 4 },
  plays: 100,
  plays_known: 60,
  albums: 0,
  artists: 7,
  settings: false,
  radio: 0,
  others: 900,
  others_ways: { search: 900 },
};

function incoming(overrides: Partial<ExchangeImport> = {}): ExchangeImport {
  return {
    id: "0123456789abcdef",
    name: "my_spotify_data.zip",
    status: "ready",
    size: 10,
    received: 10,
    part_bytes: 4,
    format: "spotify",
    preview: PREVIEW,
    done: 0,
    total: 0,
    result: null,
    error_code: null,
    ...overrides,
  };
}

const ME = { id: 1, username: "ada", role: "user", import_private: false };
const playlist = (id: number, name: string) => ({ id, name, track_count: id }) as Playlist;

const base = {
  "GET /api/auth/me": () => ME,
  "GET /api/playlists": () => [playlist(1, "Morning"), playlist(2, "Evening")],
  "GET /api/exchange/import": () => null,
};

function renderSection(route = "/settings/exchange") {
  return renderWithProviders(<ExchangeSection />, { route });
}

beforeEach(() => {
  useLocale.setState({ locale: "en" });
  useExchangeUpload.getState().cancel();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("import", () => {
  it("sends a file in pieces and shows what is in it", async () => {
    const pieces: string[] = [];
    let received = 0;
    mockFetch({
      ...base,
      "POST /api/exchange/import": (init) => {
        expect(JSON.parse(String(init?.body))).toEqual({ name: "a.m3u", size: 10 });
        return incoming({ status: "receiving", received: 0, preview: null });
      },
      "PUT /api/exchange/import/0123456789abcdef/part": async (init) => {
        const piece = init?.body as Blob;
        pieces.push(await piece.text());
        received += piece.size;
        return incoming(received < 10 ? { status: "receiving", received, preview: null } : {});
      },
    });
    renderSection();
    await screen.findByRole("button", { name: "Choose a file" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["0123456789"], "a.m3u")] } });
    await screen.findByText("my_spotify_data.zip · your data from Spotify");
    expect(pieces).toEqual(["0123", "4567", "89"]);
  });

  it("adds what is ticked, and leaves out what nobody expects", async () => {
    let sent: unknown;
    mockFetch({
      ...base,
      "GET /api/exchange/import": () => incoming(),
      "POST /api/exchange/import/0123456789abcdef/add": (init) => {
        sent = JSON.parse(String(init?.body));
        return incoming({ status: "adding" });
      },
    });
    renderSection();
    await screen.findByText("5 songs · goes into your playlist · 3 in the library · 2 to search for");
    // Two of the playlist and four liked ones, not the 900 that are only in the library of the other app.
    screen.getByText(/looks for on YouTube Music: 6\./);
    fireEvent.click(screen.getByRole("checkbox", { name: /Chill/ }));
    fireEvent.click(screen.getByRole("radio", { name: "Make new ones" }));
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    await screen.findByText("Adding…");
    expect(sent).toEqual({ lists: [0], likes: true, plays: true, private: false, same_name: "new" });
  });

  it("names the playlist that gets the songs when it is called something else", async () => {
    const lists = [{ index: 0, name: "Party", songs: 5, target: "My list", ways: { known: 5 } }];
    mockFetch({
      ...base,
      "GET /api/exchange/import": () => incoming({ preview: { ...PREVIEW, lists } }),
    });
    renderSection();
    await screen.findByText("5 songs · goes into your playlist “My list” · 5 in the library");
  });

  it("forgets the upload of whoever logs out", async () => {
    let answer: (state: ExchangeImport) => void = () => undefined;
    mockFetch({
      ...base,
      "POST /api/exchange/import": () => new Promise((resolve) => (answer = resolve)),
    });
    const seen = vi.fn();
    const sending = useExchangeUpload.getState().start(new File(["0123"], "secret.m3u"), seen);
    useExchangeUpload.getState().cancel();
    await waitFor(() => answer(incoming({ received: 4, size: 4 })));
    await sending;
    expect(seen).not.toHaveBeenCalled();
    expect(useExchangeUpload.getState()).toMatchObject({ name: null, sent: 0, size: 0, error: null });
  });

  it("sends nothing more after the logout, also when it waited to try again", async () => {
    vi.useFakeTimers();
    mockFetch({
      ...base,
      "POST /api/exchange/import": () => incoming({ status: "receiving", received: 0, size: 4 }),
    });
    const sent = vi.spyOn(api, "put").mockRejectedValue(new ApiError(0, "network_error", "away"));
    const sending = useExchangeUpload.getState().start(new File(["0123"], "a.m3u"), vi.fn());
    await vi.advanceTimersByTimeAsync(10);
    expect(sent).toHaveBeenCalledTimes(1);
    useExchangeUpload.getState().cancel();
    await vi.advanceTimersByTimeAsync(60_000);
    await sending;
    expect(sent).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it("says what was added and leads to the review", async () => {
    const result = {
      songs: 3,
      review: 2,
      review_id: 9,
      lost: 0,
      playlists: 1,
      extended: 0,
      playlist_id: 5,
      likes: 0,
      plays: 60,
      plays_left_out: 0,
      songs_heard: 60,
      albums: 0,
      albums_left_out: 0,
      artists: 0,
      settings: false,
    };
    mockFetch({ ...base, "GET /api/exchange/import": () => incoming({ status: "done", result }) });
    renderSection();
    await screen.findByText("New songs that are loading: 3");
    screen.getByText("Plays: 60");
    expect(screen.queryByText(/^Liked songs: /)).toBeNull();
    expect(screen.getByRole("link", { name: "Check matches" }).getAttribute("href")).toBe("/import/spotify/9");
    expect(screen.getByRole("link", { name: "Open playlist" }).getAttribute("href")).toBe("/playlists/5");
  });

  it("explains why a file cannot be used and takes another one", async () => {
    mockFetch({
      ...base,
      "GET /api/exchange/import": () => incoming({ status: "failed", error_code: "exchange_unknown_format" }),
    });
    renderSection();
    await screen.findByText(/Homejam does not know this kind of file/);
    screen.getByRole("button", { name: "Choose a file" });
  });
});

describe("export", () => {
  function recordExport(): { sent: unknown[]; clicked: string[] } {
    const recorded = { sent: [] as unknown[], clicked: [] as string[] };
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      recorded.clicked.push(`${this.getAttribute("href")} ${this.download}`);
    });
    mockFetch({
      ...base,
      "GET /api/playlists/7": () => playlist(7, "Of somebody else"),
      "POST /api/exchange/export": (init) => {
        recorded.sent.push(JSON.parse(String(init?.body)));
        return { url: "/api/exchange/export/1", file_name: "x.homejam", count: 3, bytes: 2048 };
      },
    });
    return recorded;
  }

  it("exports everything of the user by default", async () => {
    const recorded = recordExport();
    renderSection();
    await screen.findByRole("checkbox", { name: /Morning/ });
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    await screen.findByText(/x\.homejam is being downloaded, about 2\.0 KB/);
    expect(recorded.sent).toEqual([
      {
        format: "homejam",
        playlists: [1, 2],
        likes: true,
        songs: "own",
        audio: "none",
        likes_name: "Liked songs",
        others_name: "Other songs",
        plays: true,
        favorites: true,
        settings: true,
      },
    ]);
    expect(recorded.clicked).toEqual(["/api/exchange/export/1 x.homejam"]);
  });

  it("waits for the playlists instead of leaving them out", async () => {
    const recorded = recordExport();
    let fails = true;
    mockFetch({
      ...base,
      "GET /api/playlists": () => {
        if (fails) return new Response(JSON.stringify({ code: "forbidden", message: "" }), { status: 403 });
        return [playlist(1, "Morning")];
      },
    });
    renderSection();
    const button = screen.getByRole("button", { name: "Export" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 5000 });
    expect(button.disabled).toBe(true);
    // What was heard needs no playlists.
    fireEvent.click(screen.getByRole("button", { name: "ListenBrainz" }));
    expect(button.disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Homejam" }));
    fails = false;
    fireEvent.click(retry.isConnected ? retry : screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("checkbox", { name: /Morning/ });
    expect(button.disabled).toBe(false);
    expect(recorded.sent).toEqual([]);
  });

  it("asks for the folder only where the format needs it", async () => {
    const recorded = recordExport();
    renderSection();
    await screen.findByRole("checkbox", { name: /Morning/ });
    expect(screen.queryByLabelText(/Folder on your computer/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "rekordbox" }));
    fireEvent.change(screen.getByLabelText(/Folder on your computer/), { target: { value: "D:\\DJ" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /Evening/ }));
    fireEvent.click(screen.getByRole("button", { name: "Best quality" }));
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(recorded.sent).toHaveLength(1));
    expect(recorded.sent[0]).toEqual({
      format: "rekordbox",
      playlists: [1],
      likes: true,
      songs: "lists",
      audio: "best",
      likes_name: "Liked songs",
      others_name: "Other songs",
      folder: "D:\\DJ",
    });
  });

  it("sends only the format for what was heard", async () => {
    const recorded = recordExport();
    renderSection();
    fireEvent.click(await screen.findByRole("button", { name: "ListenBrainz" }));
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(recorded.sent).toEqual([{ format: "listenbrainz" }]));
  });

  it("begins with the playlist somebody came from, also one of others", async () => {
    const recorded = recordExport();
    renderSection("/settings/exchange?playlist=7");
    const box = (await screen.findByRole(
      "checkbox",
      { name: /Of somebody else/ },
      // Two answers one after the other, on a busy computer.
      { timeout: 4000 },
    )) as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => expect(recorded.sent).toHaveLength(1));
    expect(recorded.sent[0]).toMatchObject({ format: "m3u", playlists: [7], likes: false, songs: "lists" });
  });
});
