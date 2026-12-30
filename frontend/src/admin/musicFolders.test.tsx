import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import type { MusicFolder } from "../lib/types";
import { mockFetch, renderWithProviders } from "../test/render";
import { MusicFoldersSection } from "./MusicFoldersSection";

function folder(overrides: Partial<MusicFolder> = {}): MusicFolder {
  return {
    id: 1,
    name: "/data/music",
    private_to: null,
    problem: null,
    scanning: false,
    last_scan_at: null,
    songs: 1200,
    missing: 0,
    unreadable: 0,
    backup: false,
    ...overrides,
  };
}

const users = () => [{ id: 7, username: "anna", role: "user", created_at: "2026-01-01T00:00:00Z", track_count: 0 }];

const copies = () => ({ ahead: false, limit_bytes: 5 * 1024 ** 3, all_bytes: 40 * 1024 ** 3 });

beforeEach(() => useLocale.setState({ locale: "en" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("MusicFoldersSection", () => {
  it("puts a folder into use for one account", async () => {
    let body: unknown;
    mockFetch({
      "GET /api/users": users,
      "GET /api/admin/music-folders/copies": copies,
      "GET /api/admin/music-folders": () => [folder({ id: null, songs: 0 })],
      "POST /api/admin/music-folders": (init) => {
        body = JSON.parse(String(init?.body));
        return [folder({ private_to: { id: 7, username: "anna" }, scanning: true })];
      },
    });
    renderWithProviders(<MusicFoldersSection />);
    await screen.findByRole("option", { name: "Only anna" });
    fireEvent.change(screen.getByLabelText("Who sees the songs of /data/music"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Use folder" }));
    expect(await screen.findByText("1,200 songs · Reading…")).toBeTruthy();
    expect(body).toEqual({ name: "/data/music", private_to: 7 });
  });

  it("asks before songs disappear", async () => {
    const calls: string[] = [];
    mockFetch({
      "GET /api/users": users,
      "GET /api/admin/music-folders/copies": copies,
      "GET /api/admin/music-folders": () => [folder({ missing: 3 })],
      "DELETE /api/admin/music-folders/1/missing": () => {
        calls.push("missing");
        return [folder()];
      },
      "DELETE /api/admin/music-folders/1": () => {
        calls.push("folder");
        return [folder({ id: null })];
      },
    });
    renderWithProviders(<MusicFoldersSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Remove these songs" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(screen.queryByText(/without their file/)).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Stop using /data/music" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Stop using" }));
    expect(await screen.findByRole("button", { name: "Use folder" })).toBeTruthy();
    expect(calls).toEqual(["missing", "folder"]);
  });

  it("converts songs when they are needed, or all in advance", async () => {
    let body: unknown;
    mockFetch({
      "GET /api/users": users,
      "GET /api/admin/music-folders/copies": copies,
      "GET /api/admin/music-folders": () => [folder()],
      "PUT /api/admin/music-folders/copies": (init) => {
        body = JSON.parse(String(init?.body));
        return { ...copies(), ahead: true };
      },
    });
    renderWithProviders(<MusicFoldersSection />);
    const choice = (await screen.findByRole("checkbox", { name: "Convert all songs in advance" })) as HTMLInputElement;
    expect(choice.checked).toBe(false);
    expect(screen.getByText(/keeps about 5\.0 GB of these files; all of them would need 40\.0 GB/)).toBeTruthy();
    fireEvent.click(choice);
    expect(await screen.findByText(/about 40\.0 GB for all of them/)).toBeTruthy();
    await waitFor(() => expect(choice.checked).toBe(true));
    expect(body).toEqual({ ahead: true });
  });

  it("offers the conversion for uploads as well, and only when there is something lossless", async () => {
    let all_bytes = 0;
    mockFetch({
      "GET /api/users": users,
      "GET /api/admin/music-folders/copies": () => ({ ...copies(), all_bytes }),
      "GET /api/admin/music-folders": () => [],
    });
    const { queryClient } = renderWithProviders(<MusicFoldersSection />);
    await waitFor(() => expect(queryClient.getQueryData(["music-folders", "copies"])).toBeTruthy());
    expect(screen.queryByRole("checkbox")).toBeNull();
    all_bytes = 1024 ** 3;
    await act(() => queryClient.invalidateQueries({ queryKey: ["music-folders", "copies"] }));
    expect(await screen.findByRole("checkbox", { name: "Convert all songs in advance" })).toBeTruthy();
  });

  it("says what is wrong with a folder", async () => {
    mockFetch({
      "GET /api/users": users,
      "GET /api/admin/music-folders/copies": copies,
      "GET /api/admin/music-folders": () => [folder({ id: null, problem: "overlap" }), folder({ name: "b", problem: "empty" }),
        folder({ id: null, name: "c", problem: "not_found" }),
      ],
    });
    renderWithProviders(<MusicFoldersSection />);
    expect(await screen.findByText(/contains the data of Homejam/)).toBeTruthy();
    expect(screen.getByText(/Is the drive connected/)).toBeTruthy();
    expect(screen.getByText(/Does it exist/)).toBeTruthy();
    const buttons = screen.getAllByRole("button", { name: "Use folder" }) as HTMLButtonElement[];
    expect(buttons.map((button) => button.disabled)).toEqual([true, true]);
  });
});
