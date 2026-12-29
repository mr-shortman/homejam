import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import type { IncomingTransfer, OutgoingTransfer, TransferPreview, Transfers } from "../lib/types";
import { mockFetch, renderWithProviders } from "../test/render";
import { TransferSection } from "./TransferSection";

const PATH = "/api/admin/transfer";
const progress = { done_files: 0, total_files: 0, done_bytes: 0, total_bytes: 0, result: null, error_code: null };

function preview(overrides: Partial<TransferPreview> = {}): TransferPreview {
  return {
    accounts: [
      { id: 1, username: "pablo", choice: 7, new_name: null, songs: 2293, playlists: 4, likes: 4, plays: 383 },
      { id: 3, username: "vico", choice: "new", new_name: "vico-2", songs: 3652, playlists: 2, likes: 0, plays: 59 },
    ],
    songs: { new: 3959, new_private: 1, same: 1485, kept: 1, replaced: 1, without_audio: 0, left_out: 0 },
    playlists: { new: 1, merged: 2, left_out: 0 },
    examples: [
      { title: "Unstoppable", artist: "Sia", replaced: true, there: "FLAC", here: "OPUS 128" },
      { title: "Halo", artist: "Beyoncé", replaced: false, there: null, here: null },
    ],
    copy_files: 11225,
    copy_bytes: 28_000_000_000,
    ...overrides,
  };
}

function incoming(overrides: Partial<IncomingTransfer> = {}): IncomingTransfer {
  return {
    ...progress,
    status: "review",
    source_url: "https://old.example.com",
    expired: false,
    choices: { users: { 1: 7, 3: "new" }, same_song: "better", same_playlist: "merge" },
    preview: preview(),
    users: [
      { id: 7, username: "linus" },
      { id: 8, username: "vico" },
    ],
    free_bytes: 400_000_000_000,
    ...overrides,
  };
}

function outgoing(overrides: Partial<OutgoingTransfer> = {}): OutgoingTransfer {
  return { ...progress, status: "review", url: "https://new.example.com", offline: false, can_retry: false, ...overrides };
}

const show = (state: Partial<Transfers>) => ({ incoming: null, outgoing: null, ...state });

beforeEach(() => useLocale.setState({ locale: "en" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("TransferSection", () => {
  it("shows the code for the other server once", async () => {
    let state = show({});
    mockFetch({
      [`GET ${PATH}`]: () => state,
      [`POST ${PATH}/incoming`]: () => {
        state = show({ incoming: incoming({ status: "waiting", source_url: null, preview: null }) });
        return { code: "https://new.example.com/#bt_secret" };
      },
    });
    renderWithProviders(<TransferSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Take over a library" }));
    const field = (await screen.findByLabelText("Code for the other server")) as HTMLInputElement;
    expect(field.value).toBe("https://new.example.com/#bt_secret");
    cleanup();

    renderWithProviders(<TransferSection />);
    expect(await screen.findByText(/is not shown again/)).toBeTruthy();
    expect(screen.queryByLabelText("Code for the other server")).toBeNull();
    expect(screen.getByRole("button", { name: "New code" })).toBeTruthy();
  });

  it("sends the library to the server of a code", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      [`GET ${PATH}`]: () => show({}),
      [`POST ${PATH}/outgoing`]: (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return show({ outgoing: outgoing({ offline: true }) });
      },
    });
    renderWithProviders(<TransferSection />);
    const field = await screen.findByLabelText("Code of the receiving server");
    fireEvent.change(field, { target: { value: " https://new.example.com/#bt_x " } });
    fireEvent.click(screen.getByRole("button", { name: "Send this library" }));
    expect(await screen.findByText(/Continue on the other server/)).toBeTruthy();
    expect(screen.getByText(/keeps trying/)).toBeTruthy();
    expect(bodies).toEqual([{ code: "https://new.example.com/#bt_x" }]);
  });

  it("says what will happen, and changes it", async () => {
    const bodies: unknown[] = [];
    let state = show({ incoming: incoming() });
    mockFetch({
      [`GET ${PATH}`]: () => state,
      [`PUT ${PATH}/incoming/choices`]: (init) => {
        const choices = JSON.parse(String(init?.body));
        bodies.push(choices);
        state = show({ incoming: incoming({ choices }) });
        return state;
      },
    });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText("3,959")).toBeTruthy();
    expect(screen.getByText("1 of them private")).toBeTruthy();
    expect(screen.getByText("1 get better audio")).toBeTruthy();
    expect(screen.getByText("OPUS 128 becomes FLAC")).toBeTruthy();
    // Rows without a number are left out.
    expect(screen.queryByText("Without audio there, stay behind")).toBeNull();
    const account = screen.getByRole("combobox", { name: "vico becomes" }) as HTMLSelectElement;
    expect(account.selectedOptions[0]?.textContent).toBe("New account “vico-2”");
    fireEvent.change(account, { target: { value: "8" } });
    await waitFor(() => expect(bodies).toHaveLength(1));
    const songs = screen.getByLabelText("Songs that are here with another source") as HTMLSelectElement;
    await waitFor(() => expect(songs.disabled).toBe(false));
    fireEvent.change(songs, { target: { value: "both" } });
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies).toEqual([
      { users: { 1: 7, 3: 8 }, same_song: "better", same_playlist: "merge" },
      { users: { 1: 7, 3: 8 }, same_song: "both", same_playlist: "merge" },
    ]);
  });

  it("starts, and asks before what was copied is deleted", async () => {
    const calls: string[] = [];
    let state = show({ incoming: incoming() });
    mockFetch({
      [`GET ${PATH}`]: () => state,
      [`POST ${PATH}/incoming/start`]: () => {
        state = show({ incoming: incoming({ status: "copying", total_bytes: 200, done_bytes: 50 }) });
        return state;
      },
      [`DELETE ${PATH}/incoming`]: () => {
        calls.push("delete");
        state = show({});
        return new Response(null, { status: 204 });
      },
    });
    renderWithProviders(<TransferSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Merge now" }));
    const bar = await screen.findByRole("progressbar");
    expect(bar.getAttribute("aria-valuenow")).toBe("25");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls).toEqual([]);
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.click(dialog.getByRole("button", { name: "Cancel the transfer" }));
    expect(await screen.findByRole("button", { name: "Take over a library" })).toBeTruthy();
    expect(calls).toEqual(["delete"]);
  });

  it("does not start when it does not fit", async () => {
    mockFetch({ [`GET ${PATH}`]: () => show({ incoming: incoming({ free_bytes: 1000 }) }) });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText("That does not fit on this server.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Merge now" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("sums up what came", async () => {
    useLocale.setState({ locale: "de" });
    const result = {
      songs: 3959,
      replaced: 0,
      playlists: 1,
      playlist_songs: 0,
      likes: 0,
      plays: 0,
      accounts: ["vico-2"],
      without_audio: 6,
    };
    mockFetch({ [`GET ${PATH}`]: () => show({ incoming: incoming({ status: "done", result }) }) });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText("3.959 neue Songs")).toBeTruthy();
    expect(screen.getByText("Neue Konten: vico-2")).toBeTruthy();
    expect(screen.getByText("6 Songs ohne Audio sind zurückgeblieben")).toBeTruthy();
    expect(screen.queryByText(/besserem Ton/)).toBeNull();
    expect(screen.getByRole("button", { name: "Schließen" })).toBeTruthy();
  });

  it("tells the receiving admin why the library was refused", async () => {
    const waiting = incoming({ status: "waiting", source_url: null, preview: null, error_code: "storage_failed" });
    mockFetch({ [`GET ${PATH}`]: () => show({ incoming: waiting }) });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText(/cannot write to its data folder/)).toBeTruthy();
    expect(screen.getByText(/Waiting for the other server/)).toBeTruthy();
  });

  it("sends again with the same code after a failure", async () => {
    let state = show({ outgoing: outgoing({ status: "failed", error_code: "transfer_too_new", can_retry: true }) });
    mockFetch({
      [`GET ${PATH}`]: () => state,
      [`POST ${PATH}/outgoing/retry`]: () => (state = show({ outgoing: outgoing({ status: "connecting" }) })),
    });
    renderWithProviders(<TransferSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/Connecting/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("offers no second try when the code is worth nothing", async () => {
    const failed = outgoing({ status: "failed", error_code: "invalid_transfer_token" });
    mockFetch({ [`GET ${PATH}`]: () => show({ outgoing: failed }) });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText(/not valid any more/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("tells why it failed and tries again", async () => {
    let state = show({ incoming: incoming({ status: "failed", error_code: "storage_full" }) });
    mockFetch({
      [`GET ${PATH}`]: () => state,
      [`POST ${PATH}/incoming/start`]: () => (state = show({ incoming: incoming({ status: "merging" }) })),
    });
    renderWithProviders(<TransferSection />);
    expect(await screen.findByText("The server has no space left.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/Merging the libraries/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
  });
});
