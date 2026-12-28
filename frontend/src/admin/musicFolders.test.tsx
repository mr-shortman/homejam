import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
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

  it("says what is wrong with a folder", async () => {
    mockFetch({
      "GET /api/users": users,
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
