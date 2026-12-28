import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../../i18n";
import type { BackupNode, BackupNodes, BackupRun, CurrentBackup } from "../../lib/types";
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
    ...overrides,
  };
}

function state(nodes: BackupNode[], overrides: Partial<BackupNodes> = {}): BackupNodes {
  return {
    nodes,
    available: true,
    key_saved: true,
    hour: 2,
    next_at: ago(-5),
    copies: 0,
    places: 0,
    ...overrides,
  };
}

const admin = { "GET /api/auth/me": () => ({ id: 1, username: "ada", role: "admin" }) };

beforeEach(() => {
  useLocale.setState({ locale: "en" });
  localStorage.clear();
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
    expect(screen.getByText("1.0 GB of 4.0 GB · 1,234 of 5,000 files · 2.0 MB/s · 2:05 left")).toBeTruthy();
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
      "GET /api/nodes": () => state([node({ last_backup_at: null })], { key_saved: saved }),
      "GET /api/node-backups/key": () => ({ key: "ABCD-EFGH", saved }),
      "POST /api/node-backups/key/saved": () => {
        saved = true;
        return state([node({ last_backup_at: null })]);
      },
    });
    renderWithProviders(<NodesSection />);
    expect(((await screen.findByLabelText("Key of the backups")) as HTMLInputElement).value).toBe("ABCD-EFGH");
    expect(screen.queryByRole("button", { name: "Back up now" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "I have stored it somewhere else" }));
    expect(await screen.findByRole("button", { name: "Back up now" })).toBeTruthy();
    expect(screen.queryByLabelText("Key of the backups")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the key of the backups" }));
    expect(await screen.findByLabelText("Key of the backups")).toBeTruthy();
  });

  it("adds a node and shows token and compose file once", async () => {
    const bodies: unknown[] = [];
    mockFetch({
      ...admin,
      "GET /api/nodes": () => state([]),
      "POST /api/nodes": (init) => {
        bodies.push(JSON.parse(String(init?.body)));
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
    expect(bodies).toEqual([{ name: "Backup", place: "Parents" }]);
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
    fireEvent.click(await screen.findByRole("button", { name: "Change Attic" }));
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Upload at most (Mbit/s)"), { target: { value: "" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(bodies).toEqual([{ name: "Attic", place: "", limit_mbit: null }]));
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
    fireEvent.click(await screen.findByRole("button", { name: "New token for Attic" }));
    expect(calls).toEqual([]);
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Make a new token" }));
    expect(((await screen.findByLabelText("Token")) as HTMLInputElement).value).toBe("bd_new");
    fireEvent.click(screen.getByRole("button", { name: "Remove Attic" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(calls).toEqual(["renew", "remove"]));
    await waitFor(() => expect(screen.queryByLabelText("Token")).toBeNull());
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
    fireEvent.click(await screen.findByRole("button", { name: "Speed and history" }));
    const chart = await screen.findByRole("slider", { name: "Response time" });
    // Values that were never measured have no chart.
    expect(screen.queryByRole("slider", { name: "From the node to the server" })).toBeNull();
    fireEvent.keyDown(chart, { key: "ArrowLeft" });
    expect(chart.getAttribute("aria-valuetext")).toContain("30 ms");
    fireEvent.keyDown(chart, { key: "ArrowLeft" });
    expect(chart.getAttribute("aria-valuetext")).toContain("20 ms");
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

  it("mark the admin area", async () => {
    mockFetch({ ...admin, "GET /api/nodes": () => state([troubled]) });
    renderWithProviders(<SettingsLayout active="account">x</SettingsLayout>);
    expect(await screen.findByRole("img", { name: "needs your attention" })).toBeTruthy();
  });
});

describe("Texts and charts", () => {
  it("has a text in both languages for every code of the server", () => {
    expect(Object.keys(problemMessages.de)).toEqual(Object.keys(problemMessages.en));
    for (const code of ["node_failed", "storage_full", "backup_gone", "other_key", "damaged", "restic_failed", "internal"]) {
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
