import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import type { Explore, ExploreList, Mix, Track, YtMusicTrack } from "../lib/types";
import { useInstant } from "../player/instant";
import { resetPlayer, usePlayer } from "../player/store";
import { mockFetch, renderWithProviders } from "../test/render";
import { ExploreCard } from "./ExploreCard";
import { ExplorePage } from "./ExplorePage";
import { ListPage } from "./ListPage";
import { MixPage } from "./MixPage";
import { MoodPage } from "./MoodPage";

const MIX = "RDCLAK5uy_nRFKmL13urbE";

function song(n: number, overrides: Partial<YtMusicTrack> = {}): YtMusicTrack {
  return {
    youtube_id: `ytm${String(n).padStart(8, "0")}`,
    title: `Tune ${n}`,
    artists: ["Band"],
    artist_ids: [null],
    album: "Record",
    duration_s: 200,
    thumbnail_url: null,
    existing_track_id: null,
    ...overrides,
  };
}

const songs = (count: number, from = 1) => Array.from({ length: count }, (_, index) => song(from + index));

function explore(overrides: Partial<Explore> = {}): Explore {
  return { loading: false, problem: null, songs: songs(30), artists: [], releases: [], ...overrides };
}

/** The server answers for the song that was asked for. */
function ready(init?: RequestInit): Track {
  const body = JSON.parse(String(init?.body)) as { title: string; url: string };
  return { id: 77, title: body.title, youtube_id: body.url.slice(-11), status: "ready", artist: { id: 1, name: "Band" } } as Track;
}

const MOODS = [{ title: "Genres", moods: [{ id: "ggM%3D", title: "Rock" }] }];

function renderAt(route: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/explore" element={<ExplorePage />} />
      <Route path="/explore/moods/:id" element={<MoodPage />} />
      <Route path="/explore/mixes/:id" element={<MixPage />} />
      <Route path="/explore/lists/:id" element={<ListPage />} />
      <Route path="/playlists/:id" element={<p>Playlist page</p>} />
      <Route path="/ytmusic/albums/:id" element={<p>Album page</p>} />
    </Routes>,
    { route },
  );
}

beforeEach(() => {
  useLocale.setState({ locale: "en" });
});

afterEach(() => {
  cleanup();
  act(() => useInstant.getState().forget());
  resetPlayer();
  vi.unstubAllGlobals();
});

describe("ExplorePage", () => {
  it("plays a song and tells the server what follows", async () => {
    const asked = vi.fn(ready);
    mockFetch({
      "GET /api/explore": () => explore(),
      "GET /api/explore/moods": () => MOODS,
      "POST /api/instant": asked,
    });
    renderAt("/explore");
    fireEvent.click(await screen.findByRole("button", { name: "Play Tune 3" }));
    await waitFor(() => expect(usePlayer.getState().queue).toHaveLength(1));
    expect(usePlayer.getState().context).toEqual({ type: "explore", id: 77 });
    const body = JSON.parse(String(asked.mock.calls[0]?.[0]?.body)) as { title: string; then: YtMusicTrack[] };
    expect(body.title).toBe("Tune 3");
    // Also those the page does not show yet.
    expect(body.then).toHaveLength(27);
    expect(body.then[0]).toEqual({
      youtube_id: "ytm00000004",
      title: "Tune 4",
      artists: ["Band"],
      album: "Record",
      duration_s: 200,
    });
  });

  it("shows the first songs and the others on demand", async () => {
    mockFetch({ "GET /api/explore": () => explore(), "GET /api/explore/moods": () => MOODS });
    renderAt("/explore");
    expect(await screen.findByText("Tune 10")).toBeTruthy();
    expect(screen.queryByText("Tune 11")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show all 30" }));
    expect(screen.getByText("Tune 30")).toBeTruthy();
  });

  it("sends all other songs while the shuffle is on", async () => {
    const asked = vi.fn(ready);
    mockFetch({
      "GET /api/explore": () => explore({ songs: songs(5) }),
      "GET /api/explore/moods": () => MOODS,
      "POST /api/instant": asked,
    });
    usePlayer.setState({ shuffle: true });
    renderAt("/explore");
    fireEvent.click(await screen.findByRole("button", { name: "Play Tune 3" }));
    await waitFor(() => expect(asked).toHaveBeenCalled());
    const body = JSON.parse(String(asked.mock.calls[0]?.[0]?.body)) as { then: YtMusicTrack[] };
    expect(body.then.map((next) => next.title)).toEqual(["Tune 1", "Tune 2", "Tune 4", "Tune 5"]);
  });

  it("says that it is looking, that something is wrong, and that there is nothing to go by", async () => {
    let answer = explore({ loading: true, songs: [] });
    mockFetch({ "GET /api/explore": () => answer, "GET /api/explore/moods": () => MOODS });
    const { queryClient } = renderAt("/explore");
    expect(await screen.findByText(/^Looking for songs/)).toBeTruthy();
    // The moods do not wait for it.
    expect(await screen.findByRole("link", { name: "Rock" })).toBeTruthy();

    answer = explore({ songs: [], problem: "ytmusic_rate_limited" });
    await act(() => queryClient.invalidateQueries({ queryKey: ["explore", "today"] }));
    expect((await screen.findByRole("alert")).textContent).toContain("limiting requests");

    answer = explore({ songs: [] });
    await act(() => queryClient.invalidateQueries({ queryKey: ["explore", "today"] }));
    expect(await screen.findByText(/^Listen to some music first/)).toBeTruthy();
  });

  it("introduces artists with their songs", async () => {
    const artist = { channel_id: "UCstar", name: "Star", thumbnail_url: null, similar_to: "Mine", songs: songs(3, 50) };
    const asked = vi.fn(ready);
    mockFetch({
      "GET /api/explore": () => explore({ artists: [artist] }),
      "GET /api/explore/moods": () => MOODS,
      "POST /api/instant": asked,
    });
    renderAt("/explore");
    const link = await screen.findByRole("link", { name: /Star/ });
    expect(link.getAttribute("href")).toBe("/ytmusic/artists/UCstar");
    expect(within(link).getByText("Like Mine")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Play Tune 51" }));
    await waitFor(() => expect(asked).toHaveBeenCalled());
    const body = JSON.parse(String(asked.mock.calls[0]?.[0]?.body)) as { then: YtMusicTrack[] };
    expect(body.then.map((next) => next.title)).toEqual(["Tune 52"]);
  });

  describe("a new release", () => {
    const release = {
      browse_id: "MPREb_1",
      title: "Fresh",
      artists: ["Band"],
      kind: "album" as const,
      year: 2026,
      thumbnail_url: null,
      released_at: "2026-12-28T00:00:00Z",
      album_id: null,
    };

    function renderRelease(album: () => unknown) {
      const asked = vi.fn(ready);
      mockFetch({
        "GET /api/explore": () => explore({ songs: [], releases: [release] }),
        "GET /api/explore/moods": () => MOODS,
        "GET /api/ytmusic/albums/MPREb_1": album,
        "POST /api/instant": asked,
      });
      renderAt("/explore");
      return asked;
    }

    it("plays without its page", async () => {
      renderRelease(() => ({ tracks: [song(1, { youtube_id: null }), song(2), song(3)] }));
      fireEvent.click(await screen.findByRole("button", { name: "Play Fresh" }));
      await waitFor(() => expect(usePlayer.getState().queue[0]?.title).toBe("Tune 2"));
    });

    it("does not interrupt what was chosen meanwhile", async () => {
      let answer: (value: unknown) => void = () => undefined;
      const asked = renderRelease(() => new Promise((resolve) => (answer = resolve)));
      fireEvent.click(await screen.findByRole("button", { name: "Play Fresh" }));
      await waitFor(() => expect(useInstant.getState().loading).toBe("release MPREb_1"));
      act(() => usePlayer.getState().playContext([{ id: 5, status: "ready" } as Track], 0, { type: "tracks", id: null }));
      await act(async () => {
        answer({ tracks: [song(2)] });
        await Promise.resolve();
      });
      expect(asked).not.toHaveBeenCalled();
      expect(usePlayer.getState().queue[0]?.id).toBe(5);
    });
  });
});

describe("lists made for the user", () => {
  const today = new Date().toISOString().slice(0, 10);
  const lastWeek = new Date(Date.now() - 8 * 24 * 3600_000).toISOString().slice(0, 10);
  const mix: ExploreList = { id: 5, kind: "day", day: today, number: 1, artists: ["Band", "Star"], covers: [], song_count: 3 };
  const mine = { id: 9, title: "Mine", youtube_id: "upload", status: "ready", artist: { id: 1, name: "Band" } } as Track;
  const listed = [song(1), song(2, { title: "Mine", youtube_id: "upload", existing_track_id: 9, track: mine }), song(3)];

  function renderList(route: string, more: Parameters<typeof mockFetch>[0] = {}) {
    mockFetch({
      "GET /api/explore": () =>
        explore({
          lists: [mix, { ...mix, id: 6, kind: "week", number: 0 }, { ...mix, id: 7, kind: "week", number: 0, day: lastWeek }],
        }),
      "GET /api/explore/moods": () => MOODS,
      "GET /api/explore/lists/5": () => ({ ...mix, songs: listed }),
      "POST /api/instant": ready,
      ...more,
    });
    return renderAt(route);
  }

  it("stand first on the page", async () => {
    renderList("/explore");
    expect((await screen.findByRole("link", { name: "Daily mix 1" })).getAttribute("href")).toBe("/explore/lists/5");
    expect(screen.getByRole("link", { name: "Your week" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Last week" })).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 2 })[0]?.textContent).toBe("Made for you");
  });

  it("are not missed while they are made, nor by an older server", async () => {
    let answer = explore({ lists: [], lists_loading: true });
    mockFetch({ "GET /api/explore": () => answer, "GET /api/explore/moods": () => MOODS });
    const { queryClient } = renderAt("/explore");
    expect(await screen.findByText(/^Putting your mixes/)).toBeTruthy();
    expect(screen.getByText("Tune 1")).toBeTruthy();
    answer = explore();
    await act(() => queryClient.invalidateQueries({ queryKey: ["explore", "today"] }));
    await waitFor(() => expect(screen.queryByText(/^Putting your mixes/)).toBeNull());
    expect(screen.queryByText("Made for you")).toBeNull();
  });

  it("play from the card", async () => {
    renderList("/explore");
    fireEvent.click(await screen.findByRole("button", { name: "Play Daily mix 1" }));
    await waitFor(() => expect(usePlayer.getState().queue[0]?.title).toBe("Tune 1"));
  });

  it("play a song of the library at once, and the server learns what follows", async () => {
    const then = vi.fn();
    renderList("/explore/lists/5", { "POST /api/instant/then": then });
    fireEvent.click(await screen.findByRole("button", { name: "Play Mine" }));
    expect(usePlayer.getState().queue.map((track) => track.id)).toEqual([9]);
    expect(usePlayer.getState().context).toEqual({ type: "explore", id: 9 });
    await waitFor(() => expect(then).toHaveBeenCalled());
    const body = JSON.parse(String((then.mock.calls[0]?.[0] as RequestInit).body)) as unknown;
    expect(body).toEqual({
      track_id: 9,
      then: [{ youtube_id: "ytm00000003", title: "Tune 3", artists: ["Band"], album: "Record", duration_s: 200 }],
    });
    // It is the one that plays now.
    expect(screen.getByRole("button", { name: "Pause Mine" })).toBeTruthy();
  });

  it("name the songs of the library by their ids", async () => {
    const asked = vi.fn(ready);
    renderList("/explore/lists/5", { "POST /api/instant": asked });
    fireEvent.click(await screen.findByRole("button", { name: "Play" }));
    await waitFor(() => expect(asked).toHaveBeenCalled());
    const body = JSON.parse(String(asked.mock.calls[0]?.[0]?.body)) as { then: { track_id?: number; youtube_id?: string }[] };
    expect(body.then.map((next) => next.track_id ?? next.youtube_id)).toEqual([9, "ytm00000003"]);
  });

  it("become a playlist", async () => {
    const made = vi.fn(() => ({ id: 3 }));
    renderList("/explore/lists/5", { "POST /api/explore/lists/5/playlist": made });
    fireEvent.click(await screen.findByRole("button", { name: "Make a playlist" }));
    expect((screen.getByLabelText<HTMLInputElement>("Name")).value).toMatch(/^Daily mix 1 · /);
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    expect(await screen.findByText("Playlist page")).toBeTruthy();
    expect(made).toHaveBeenCalled();
  });

  it("say when they are gone", async () => {
    renderList("/explore/lists/4", {
      "GET /api/explore/lists/4": () =>
        new Response(JSON.stringify({ error: { code: "explore_list_not_found", message: "" } }), { status: 404 }),
    });
    expect((await screen.findByRole("alert")).textContent).toContain("not there any more");
  });
});

it("goes from a mood to a mix and plays it", async () => {
  const mix: Mix = { id: MIX, title: "Loud", description: "Guitars", thumbnail_url: null, songs: songs(2) };
  const languages: string[] = [];
  mockFetch({
    "GET /api/explore/moods/ggM%253D": () => ({ title: "Rock", groups: [{ title: "Best", mixes: [mix] }] }),
    [`GET /api/explore/mixes/${MIX}`]: () => {
      languages.push(MIX);
      return mix;
    },
    "POST /api/instant": ready,
  });
  renderAt(`/explore/moods/${encodeURIComponent("ggM%3D")}`);
  expect(await screen.findByRole("heading", { name: "Rock" })).toBeTruthy();
  fireEvent.click(await screen.findByRole("link", { name: "Loud" }));
  fireEvent.click(await screen.findByRole("button", { name: "Play" }));
  await waitFor(() => expect(usePlayer.getState().queue[0]?.title).toBe("Tune 1"));
  expect(screen.getByText("2 songs")).toBeTruthy();
});

it("leads from the home page to the explore page", () => {
  renderWithProviders(<ExploreCard covers={["https://img.test/1.jpg"]} />);
  expect(screen.getByRole("link", { name: /^Explore/ }).getAttribute("href")).toBe("/explore");
});
