import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../../i18n";
import type { BackupNode, BackupNodes, BackupRun, CurrentBackup, MusicLoad, NodeMusic } from "../../lib/types";
import { SettingsLayout } from "../../settings/SettingsLayout";
import { mockFetch, renderWithProviders } from "../../test/render";
import { backupMessages, errorKey, problemMessages } from "./messages";
import { NodeNotice } from "./NodeNotice";
import { nodeComposeFile, NodesSection } from "./NodesSection";
import { lines, niceMax } from "./SpeedChart";

const HOUR = 3_600_000;
const ago = (hours: number) => new Date(Date.now() - hours * HOUR).toISOString();

function node(overrides: Partial<BackupNode> = {}): BackupNode {
  return {
    id: 1,
    name: "Attic",
    place: "",
    online: true,
    last_seen_at: ago(0),
    created_at: ago(100),
    version: "0.1.0",
    storage: { total_bytes: 100 * 1024 ** 3, free_bytes: 60 * 1024 ** 3, used_bytes: 0, deleted_bytes: 0 },
    speeds: { rtt_ms: 20, up_mbit: 40, down_mbit: 90, disk_ms: 8, disk_mb_s: 120 },
    problems: [],
    paused_at: null,
    limit_mbit: null,
    queued: false,
    current: null,
    last_run: null,
    last_backup_at: ago(5),
    last_check_at: null,
    last_check_ok: null,
    loads_music: true,
    load: { state: "ready", until: null, songs_today: 0, songs_now: 0 },
    keeps_music: true,
    delivers: true,
    songs_in_backup: true,
    leaving: false,
    music: null,
    ...overrides,
  };
}

function run(overrides: Partial<BackupRun> = {}): BackupRun {
  return {
    id: 1,
    status: "done",
    started_at: ago(2),
    finished_at: ago(1),
    steps: [{ phase: "upload", started_at: ago(2) }],
    files: 10,
    total_bytes: 30 * 1024 ** 3,
    added_bytes: 5 * 1024 ** 2,
    unreadable: false,
    error_code: null,
    error_text: null,
    ...overrides,
  };
}

function current(overrides: Partial<CurrentBackup> = {}): CurrentBackup {
  return {
    run_id: 1,
    started_at: ago(1),
    phase: "upload",
    stopping: false,
    files_done: 1234,
    files_total: 5000,
    bytes_done: 1024 ** 3,
    bytes_total: 4 * 1024 ** 3,
    seconds_left: 125,
    bytes_per_s: 2 * 1024 ** 2,
    moved_bytes: 512 * 1024 ** 2,
    ...overrides,
  };
}

function state(nodes: BackupNode[], overrides: Partial<BackupNodes> = {}): BackupNodes {
  return {
    nodes,
    available: true,
    key: "saved",
    hour: 2,
    next_at: ago(-5),
    copies: 0,
    away: 0,
    places: 0,
    load: { state: "ready", until: null, songs_today: 0, songs_now: 0 },
    ...overrides,
  };
}

/** In the menu of a node. */
async function choose(name: string, item: string) {
  fireEvent.click(await screen.findByRole("button", { name: `Options for ${name}` }));
  fireEvent.click(await screen.findByRole("menuitem", { name: item }));
}

const admin = { "GET /api/auth/me": () => ({ id: 1, username: "ada", role: "admin" }) };

beforeEach(() => {
  useLocale.setState({ locale: "en" });
  localStorage.clear();
  // jsdom has no layout.
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("NodesSection", () => {
  it("shows what a backup does, and pauses, cancels and goes on", async () => {
    const calls: string[] = [];
    let shown = node({ current: current() });
    const answer = (action: string, next: BackupNode) => () => {
      calls.push(action);
      shown = next;
      return state([shown]);
    };
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([shown]),
      "POST /api/nodes/1/backup/pause": answer("pause", node({ paused_at: ago(0), last_run: run({ status: "paused" }) })),
      "POST /api/nodes/1/backup/start": answer("start", node({ queued: true })),
      "POST /api/nodes/1/backup/cancel": answer("cancel", node()),
    });
    renderWithProviders(<NodesSection />);
    const bar = await screen.findByRole("progressbar", { name: "Uploading" });
    expect(bar.getAttribute("aria-valuenow")).toBe("25");
    expect(screen.getByText("looked through 1.0 GB of 4.0 GB · 1,234 of 5,000 files · 512.0 MB transferred · 2.0 MB/s · 2:05 left")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(await screen.findByText(/Backups paused/)).toBeTruthy();
    expect(screen.getByText(/goes on from there/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Go on" }));
    expect(await screen.findByText("Waits for its turn")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("Last complete backup 5 hours ago")).toBeTruthy();
    expect(calls).toEqual(["pause", "start", "cancel"]);
  });

  it("wants the key to be stored before anything is backed up", async () => {
    let saved = false;
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node({ last_backup_at: null })], { key: saved ? "saved" : "new" }),
      "GET /api/node-backups/key": () => ({ key: "ABCD-EFGH", saved }),
      "POST /api/node-backups/key/saved": (init) => {
        expect(JSON.parse(String(init?.body))).toEqual({ key: "ABCD-EFGH" });
        saved = true;
        return state([node({ last_backup_at: null })]);
      },
    });
    const { queryClient } = renderWithProviders(<NodesSection />);
    expect(((await screen.findByLabelText("Key of the backups")) as HTMLInputElement).value).toBe("ABCD-EFGH");
    expect(screen.queryByRole("button", { name: "Back up now" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "I have stored it somewhere else" }));
    expect(await screen.findByRole("button", { name: "Back up now" })).toBeTruthy();
    expect(screen.queryByLabelText("Key of the backups")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the key of the backups" }));
    expect(await screen.findByLabelText("Key of the backups")).toBeTruthy();
    // Hidden means gone, also from memory.
    fireEvent.click(screen.getByRole("button", { name: "Hide the key" }));
    await waitFor(() => expect(queryClient.getQueryData(["nodes", "key"])).toBeUndefined());
  });

  it("asks for the stored key when the server has lost it", async () => {
    const calls: string[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()], { key: "missing" }),
      "POST /api/node-backups/key/restore": (init) => {
        calls.push(String(init?.body));
        return new Response(JSON.stringify({ error: { code: "wrong_backup_key", message: "" } }), {
          status: 422,
          headers: { "Content-Type": "application/json" },
        });
      },
      "POST /api/node-backups/key/forget": () => {
        calls.push("forget");
        return state([node()], { key: "new" });
      },
    });
    renderWithProviders(<NodesSection />);
    fireEvent.change(await screen.findByLabelText("Key of the backups"), { target: { value: "abcd" } });
    expect(screen.queryByRole("button", { name: "Back up now" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Use this key" }));
    expect((await screen.findByRole("alert")).textContent).toContain("not the key you stored");
    fireEvent.click(screen.getByRole("button", { name: "I no longer have it" }));
    expect(calls).toEqual(['{"key":"abcd"}']);
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Make a new key" }));
    await waitFor(() => expect(calls).toHaveLength(2));
  });

  it("keeps the buttons in their places, so that a double click does nothing else", async () => {
    let shown = node();
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([shown]),
      "POST /api/nodes/1/backup/start": () => state([(shown = node({ queued: true }))]),
    });
    renderWithProviders(<NodesSection />);
    const names = () => screen.getAllByRole("button").map((button) => button.textContent);
    const start = await screen.findByRole("button", { name: "Back up now" });
    const before = names();
    fireEvent.click(start);
    await screen.findByText("Waits for its turn");
    expect(screen.getByRole("button", { name: "Back up now" })).toBe(start);
    expect((start as HTMLButtonElement).disabled).toBe(true);
    expect(names().slice(0, before.indexOf("Pause") + 1)).toEqual(before.slice(0, before.indexOf("Pause") + 1));
  });

  it("does not say 100 % while something is still sent", async () => {
    const all = 4 * 1024 ** 3;
    mockFetch({ ...admin, "GET /api/nodes": () => state([node({ current: current({ bytes_done: all, bytes_total: all }) })]) });
    renderWithProviders(<NodesSection />);
    const bar = await screen.findByRole("progressbar", { name: "Sending the rest" });
    expect(bar.getAttribute("aria-valuenow")).toBeNull();
    expect(screen.getByText("512.0 MB transferred · 2.0 MB/s")).toBeTruthy();
  });

  it("shows what went wrong where it happened, and keeps what was typed", async () => {
    const broken = () => new Response(JSON.stringify({ error: { code: "forbidden", message: "" } }), { status: 403, headers: { "Content-Type": "application/json" } });
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node(), node({ id: 2, name: "Cellar" })]),
      "POST /api/nodes/2/backup/pause": broken,
      "PATCH /api/nodes/2": broken,
    });
    renderWithProviders(<NodesSection />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Pause" }))[1]!);
    const card = screen.getByText("Cellar").closest("li")!;
    expect((await within(card).findByRole("alert")).textContent).toBe("You are not allowed to do that.");
    await choose("Cellar", "Change");
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Name of the node"), { target: { value: "Attic 2" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    expect(await dialog.findByRole("alert")).toBeTruthy();
    expect((dialog.getByLabelText("Name of the node") as HTMLInputElement).value).toBe("Attic 2");
  });

  it.each([
    [1, 0, 0, "1 complete copy, at the same place"],
    [2, 0, 0, "2 complete copies, all at the same place"],
    [1, 1, 1, "1 complete copy, away from the server."],
    [2, 1, 1, "2 complete copies, 1 of them away from the server."],
    [2, 2, 1, "2 complete copies, in one place away"],
    [3, 3, 2, "3 complete copies, in 2 places away"],
  ])("counts %i copies, %i away in %i places", async (copies, away, places, text) => {
    mockFetch({ ...admin, "GET /api/nodes": () => state([node()], { copies, away, places }) });
    renderWithProviders(<NodesSection />);
    expect(await screen.findByText(text, { exact: false })).toBeTruthy();
  });

  it("adds a node and shows token and compose file once", async () => {
    const bodies: unknown[] = [];
    let list: BackupNode[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state(list),
      "POST /api/nodes": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        list = [node({ last_seen_at: null, online: false, storage: null })];
        return { id: 1, token: "bd_secret" };
      },
    });
    renderWithProviders(<NodesSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Add node" }));
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Place"), { target: { value: " Parents " } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    expect(((await screen.findByLabelText("Token")) as HTMLInputElement).value).toBe("bd_secret");
    const file = screen.getByLabelText("compose.node.yaml") as HTMLTextAreaElement;
    expect(file.value).toBe(nodeComposeFile(window.location.origin, "bd_secret"));
    expect(bodies).toEqual([{ name: "Backup", place: "Parents", loads_music: true, keeps_music: true, delivers: true }]);
  });

  it.each<[Partial<MusicLoad>, string]>([
    [{ songs_today: 1234, songs_now: 2 }, "Loads music · 1,234 songs in 24 hours · loading 2 now"],
    [{ songs_today: 1 }, "Loads music · 1 song in 24 hours"],
    [{ state: "blocked", until: ago(-1) }, "YouTube blocks its line until"],
    [{ state: "resting" }, "Loads no music for some minutes"],
    [{ state: "off" }, "Loads no music"],
    [{ state: "refused" }, "LOAD_MUSIC is not true on the node"],
  ])("says how a node loads music: %o", async (values, text) => {
    const load = { ...node().load, ...values };
    mockFetch({ ...admin, "GET /api/nodes": () => state([node({ load })]) });
    renderWithProviders(<NodesSection />);
    expect(await screen.findByText(text, { exact: false })).toBeTruthy();
  });

  it("says who loaded the songs, and that the nodes go on when the server is blocked", async () => {
    const load = { ...node().load, songs_today: 30 };
    const nodes = [node({ place: "Mum", load }), node({ id: 2, place: "Anna", load: { ...load, songs_today: 12 } })];
    let own: MusicLoad = { ...load, songs_today: 100 };
    let list = nodes;
    mockFetch({ ...admin, "GET /api/nodes": () => state(list, { load: own }) });
    const { unmount } = renderWithProviders(<NodesSection />);
    expect(await screen.findByText("Songs in the last 24 hours: 100 by the server, 42 by nodes.")).toBeTruthy();
    expect(screen.queryByText("YouTube blocks the line of the server", { exact: false })).toBeNull();
    unmount();
    own = { ...own, state: "blocked", until: ago(-1) };
    const second = renderWithProviders(<NodesSection />);
    expect(await screen.findByText("The nodes go on loading.", { exact: false })).toBeTruthy();
    second.unmount();
    // Next to the server it is the same line.
    list = [node({ load })];
    renderWithProviders(<NodesSection />);
    expect(await screen.findByText("YouTube blocks the line of the server", { exact: false })).toBeTruthy();
    expect(screen.queryByText("The nodes go on loading.", { exact: false })).toBeNull();
  });

  it("keeps a node from loading music", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()]),
      "PATCH /api/nodes/1": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return state([node({ loads_music: false })]);
      },
    });
    renderWithProviders(<NodesSection />);
    await choose("Attic", "Change");
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.click(dialog.getByRole("checkbox", { name: "Loads music for the server" }));
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(bodies).toEqual([{ name: "Attic", place: "", loads_music: false, keeps_music: true, delivers: true, songs_in_backup: true, limit_mbit: null }]));
  });

  it("changes the limit and takes it back", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node({ limit_mbit: 20 })]),
      "PATCH /api/nodes/1": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return state([node()]);
      },
    });
    renderWithProviders(<NodesSection />);
    await choose("Attic", "Change");
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Highest upload speed (Mbit/s)"), { target: { value: "" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(bodies).toEqual([{ name: "Attic", place: "", loads_music: true, keeps_music: true, delivers: true, songs_in_backup: true, limit_mbit: null }]));
  });

  it("asks before it removes a node or its token", async () => {
    const calls: string[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()]),
      "DELETE /api/nodes/1": () => {
        calls.push("remove");
        return new Response(null, { status: 204 });
      },
      "POST /api/nodes/1/token": () => {
        calls.push("renew");
        return { id: 1, token: "bd_new" };
      },
    });
    renderWithProviders(<NodesSection />);
    await choose("Attic", "New token");
    expect(calls).toEqual([]);
    expect(screen.getByRole("dialog", { name: "New token for Attic?" })).toBeTruthy();
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Make a new token" }));
    expect(((await screen.findByLabelText("Token")) as HTMLInputElement).value).toBe("bd_new");
    await choose("Attic", "Remove");
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(calls).toEqual(["renew", "remove"]));
    await waitFor(() => expect(screen.queryByLabelText("Token")).toBeNull());
  });

  const songs = (overrides: Partial<NodeMusic> = {}): NodeMusic => ({
    takes: "all",
    storage: null,
    problem: null,
    library: false,
    songs: 1200,
    bytes: 6 * 1024 ** 3,
    waiting: 0,
    waiting_bytes: 0,
    url: "https://b.example",
    reach: "ok",
    listeners: 0,
    ...overrides,
  });

  it.each<[Partial<NodeMusic>, Partial<BackupNode>, RegExp]>([
    [{ waiting: 30, waiting_bytes: 1024 ** 3 }, {}, /^1,200 songs · 6\.0 GB · 30 to come \(1\.0 GB\)$/],
    [{ listeners: 3 }, {}, /^Sends songs directly to listeners · 3 listening$/],
    [{ reach: "no_answer" }, {}, /^Listeners cannot reach it: https:\/\/b\.example does not answer/],
    [{ takes: null, songs: 0 }, {}, /KEEP_MUSIC is not set/],
    [{ waiting: 9000, waiting_bytes: 600 * 1024 ** 3 }, {}, /^This much is faster on a disk/],
    [{ waiting: 5 }, { leaving: true }, /^Is being emptied: 5 songs still come back/],
  ])("says what a node has of the songs: %o", async (music, more, expected) => {
    mockFetch({ ...admin, "GET /api/nodes": () => state([node({ music: songs(music), ...more })]) });
    renderWithProviders(<NodesSection />);
    expect(await screen.findByText(expected)).toBeTruthy();
  });

  it("empties a node with the only copies before it is removed", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node({ music: songs() })]),
      "DELETE /api/nodes/1": () =>
        new Response(JSON.stringify({ error: { code: "node_has_only_copies", message: "", songs: 7 } }), { status: 409 }),
      "PATCH /api/nodes/1": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return state([node({ music: songs({ waiting: 7 }), leaving: true })]);
      },
    });
    renderWithProviders(<NodesSection />);
    await choose("Attic", "Remove");
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remove" }));
    const dialog = await screen.findByRole("dialog", { name: "7 songs are only on Attic" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Empty it first" }));
    expect(await screen.findByText(/7 songs still come back/)).toBeTruthy();
    expect(bodies).toEqual([{ leaving: true }]);
  });

  it("keeps a node after all that is being emptied", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node({ music: songs({ waiting: 7 }), leaving: bodies.length === 0 })]),
      "PATCH /api/nodes/1": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return state([node({ music: songs() })]);
      },
    });
    renderWithProviders(<NodesSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Keep this node" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Keep this node" })).toBeNull());
    expect(screen.queryByText(/still come back/)).toBeNull();
    expect(bodies).toEqual([{ leaving: false }]);
  });

  it("asks for the speed of the line", async () => {
    const bodies: unknown[] = [];
    const network = { uplink_mbit: null, listeners: 2, reserved_mbit: 1.8, music_limit_gb: null };
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()]),
      "GET /api/admin/network": () => network,
      "PATCH /api/admin/network": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
        return { ...network, uplink_mbit: 13 };
      },
    });
    renderWithProviders(<NodesSection />);
    const field = (await screen.findByLabelText("Upload of the server (Mbit/s)")) as HTMLInputElement;
    expect(screen.getByText("Now 2 listen over this line and need 1.8 Mbit/s.")).toBeTruthy();
    const save = within(field.closest("form")!).getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.change(field, { target: { value: "13" } });
    fireEvent.click(save);
    await waitFor(() => expect(bodies).toEqual([{ uplink_mbit: 13 }]));
    await waitFor(() => expect(field.value).toBe("13"));
  });

  it("moves rarely played songs to nodes only when an admin wants it", async () => {
    const bodies: unknown[] = [];
    let limit: number | null = null;
    const network = () => ({ uplink_mbit: null, listeners: 0, reserved_mbit: 0, music_limit_gb: limit });
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()]),
      "GET /api/admin/network": network,
      "PATCH /api/admin/network": (init) => {
        const body = JSON.parse(String(init?.body)) as { music_limit_gb: number | null };
        bodies.push(body);
        limit = body.music_limit_gb;
        return network();
      },
    });
    renderWithProviders(<NodesSection />);
    const choice = (await screen.findByRole("checkbox", { name: "Move rarely played songs to nodes" })) as HTMLInputElement;
    const save = within(choice.closest("form")!).getByRole("button", { name: "Save" });
    expect(choice.checked).toBe(false);
    expect(screen.queryByLabelText("Music that stays on the server (GB)")).toBeNull();
    fireEvent.click(choice);
    fireEvent.change(screen.getByLabelText("Music that stays on the server (GB)"), { target: { value: "80" } });
    fireEvent.click(save);
    await waitFor(() => expect(bodies).toEqual([{ music_limit_gb: 80 }]));
    await waitFor(() => expect(choice.checked).toBe(true));
    fireEvent.click(choice);
    fireEvent.click(save);
    await waitFor(() => expect(bodies).toEqual([{ music_limit_gb: 80 }, { music_limit_gb: null }]));
  });

  it("shows speed and history", async () => {
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([node()], { copies: 1, places: 0 }),
      "GET /api/nodes/1/samples": () => [
        { at: ago(3), rtt_ms: 20, up_mbit: null, down_mbit: null, disk_ms: null, disk_mb_s: 90, free_bytes: 1 },
        { at: ago(1), rtt_ms: 30, up_mbit: null, down_mbit: null, disk_ms: null, disk_mb_s: 80, free_bytes: 1 },
      ],
      "GET /api/nodes/1/runs": () => [
        run({ id: 2, status: "failed", error_code: "node_failed", error_text: "Fatal: no answer", added_bytes: null }),
        run(),
      ],
    });
    renderWithProviders(<NodesSection />);
    expect(await screen.findByText(/1 complete copy, at the same place/)).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Details" }));
    const chart = await screen.findByRole("slider", { name: "Response time" });
    // Values that were never measured have no chart.
    expect(screen.queryByRole("slider", { name: "From the node to the server" })).toBeNull();
    expect(chart.getAttribute("aria-valuetext")).toContain("30 ms");
    fireEvent.keyDown(chart, { key: "ArrowLeft" });
    expect(chart.getAttribute("aria-valuetext")).toContain("20 ms");
    fireEvent.keyDown(chart, { key: "End" });
    expect(chart.getAttribute("aria-valuetext")).toContain("30 ms");
    expect(await screen.findByText("Fatal: no answer")).toBeTruthy();
    expect(screen.getByText("The node stopped answering.")).toBeTruthy();
    expect(screen.getByText("took 1:00:00 · 5.0 MB new of 30.0 GB")).toBeTruthy();
  });
});

describe("Warnings", () => {
  const troubled = node({ problems: ["offline", "backup_old"] });

  it("are shown to admins until something else is wrong", async () => {
    let shown = troubled;
    mockFetch({ ...admin, "GET /api/nodes": () => state([shown]) });
    const first = renderWithProviders(<NodeNotice />);
    expect(await screen.findByText("Not reachable.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hide" }));
    expect(screen.queryByText("Not reachable.")).toBeNull();
    first.unmount();
    shown = node({ problems: ["damaged"] });
    renderWithProviders(<NodeNotice />);
    expect(await screen.findByText(/damaged data/)).toBeTruthy();
  });

  it("never reach others, who do not even ask", async () => {
    const asked = vi.fn(() => state([troubled]));
    mockFetch({ "GET /api/auth/me": () => ({ id: 2, username: "bob", role: "user" }), "GET /api/nodes": asked });
    const { queryClient } = renderWithProviders(<NodeNotice />);
    await waitFor(() => expect(queryClient.getQueryData(["me"])).toBeTruthy());
    expect(screen.queryByRole("status")).toBeNull();
    expect(asked).not.toHaveBeenCalled();
  });

  it("disappear with the rights of an admin", async () => {
    mockFetch({ ...admin, "GET /api/nodes": () => state([troubled]) });
    const { queryClient } = renderWithProviders(<NodeNotice />);
    expect(await screen.findByRole("status")).toBeTruthy();
    act(() => queryClient.setQueryData(["me"], { id: 1, username: "ada", role: "user" }));
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  });

  it("mark the admin area", async () => {
    mockFetch({ ...admin, "GET /api/nodes": () => state([troubled]) });
    renderWithProviders(<SettingsLayout active="account">x</SettingsLayout>);
    // In the list for narrow pages and in the one beside the content.
    expect(await screen.findByRole("link", { name: "Admin needs your attention" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Nodes and backups needs your attention" }).getAttribute("href")).toBe("/admin/nodes");
  });
});

describe("Texts and charts", () => {
  it("has a text in both languages for every code of the server", () => {
    expect(Object.keys(problemMessages.de)).toEqual(Object.keys(problemMessages.en));
    for (const code of ["node_failed", "storage_full", "backup_gone", "other_key", "damaged", "restic_failed", "check_failed", "untrusted", "internal"]) {
      expect(errorKey(code) in backupMessages.en).toBe(true);
    }
    expect(errorKey("something new")).toBe("internal");
    expect(errorKey(null)).toBe("internal");
  });

  it("ends the axis at a round number and leaves gaps", () => {
    expect([0, 1, 7, 12, 99, 101, 0.3].map(niceMax)).toEqual([1, 1, 10, 20, 100, 200, 0.5]);
    const points = [0, 1, 20].map((hour) => ({ at: hour * HOUR, value: 1 }));
    expect(lines(points, (at) => at / HOUR, (value) => value)).toBe("M0.0 1.0h0L1.0 1.0M20.0 1.0h0");
  });
});
