import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useLocale } from "../i18n";
import { clientId, deviceId } from "../lib/device";
import type { Device } from "../lib/types";
import { clientTarget, fakeTrack } from "../test/fakePlayerServer";
import { mockFetch, renderWithProviders } from "../test/render";
import { ToastViewport } from "../ui/Toast";
import { usePanels } from "./panelStore";
import { MiniPlayer } from "./MiniPlayer";
import { PlayerBar } from "./PlayerBar";
import { PlayerNotices } from "./PlayerNotices";
import { SidePanel } from "./SidePanel";
import { playerSync } from "./session";
import { resetPlayer, usePlayer } from "./store";

const pc = clientTarget("pc", { name: "Chrome on Linux", volume: 0.4 });

function device(overrides: Partial<Device>): Device {
  return { ...clientTarget("x"), online: true, active: false, is_group: false, last_seen_at: null,
    party: true, ...overrides };
}

function playOnPc() {
  usePlayer.setState({
    queue: [fakeTrack(1)],
    index: 0,
    isPlaying: true,
    role: "remote",
    target: pc,
  });
}

beforeEach(() => {
  useLocale.setState({ locale: "en" });
  resetPlayer();
  mockFetch({
    "GET /api/devices": () => [
      device({ id: "pc", name: "Chrome on Linux", active: true }),
      device({ id: "tab2", device_id: deviceId, name: "Second tab" }),
      device({ id: "phone", name: "iPhone", type: "phone" }),
      device({ kind: "output", id: "3", name: "Kitchen", type: "sonos", online: false }),
      device({ kind: "output", id: "4", name: "House", type: "cast", is_group: true }),
    ],
  });
});

afterEach(() => {
  cleanup();
  usePanels.setState({ panel: null, fullOpen: false });
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  resetPlayer();
});

describe("several speakers", () => {
  const speaker = (id: string, name: string, active = false, online = true) =>
    device({ kind: "output", id, name, type: "snapcast", group_key: "1", active, online });

  function open(speakers: Device[], answer: (body: Record<string, unknown>) => unknown) {
    mockFetch({
      "GET /api/devices": () => [...speakers, device({ kind: "output", id: "9", name: "Sonos", type: "sonos" })],
      "POST /api/player/transfer": (init) => answer(JSON.parse(String(init?.body)) as Record<string, unknown>),
    });
    const active = speakers.filter((item) => item.active);
    const target = active[0] !== undefined ? { ...active[0], speakers: active } : pc;
    usePlayer.setState({ queue: [fakeTrack(1)], index: 0, isPlaying: true, role: "remote", target });
    usePanels.setState({ panel: "devices" });
    renderWithProviders(
      <>
        <SidePanel />
        <ToastViewport />
      </>,
    );
  }

  it("adds a speaker to the one that plays and takes it out again", async () => {
    const sent: Record<string, unknown>[] = [];
    open([speaker("1", "Kitchen", true), speaker("2", "Bath"), speaker("3", "Attic", false, false)], (body) => {
      sent.push(body);
      return new Response(JSON.stringify({ error: { code: "device_offline", message: "" } }), { status: 409 });
    });
    const kitchen = (await screen.findByRole("checkbox", { name: "Also play on Kitchen" })) as HTMLInputElement;
    // The music has to play somewhere.
    expect([kitchen.checked, kitchen.disabled]).toEqual([true, true]);
    expect(screen.queryByRole("checkbox", { name: /Sonos|Attic/ })).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Also play on Bath" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ kind: "output", id: "1", others: ["2"], take: false });
  });

  it("asks before it takes a speaker from somebody", async () => {
    const takes: unknown[] = [];
    open([speaker("1", "Kitchen"), speaker("2", "Bath")], (body) => {
      takes.push(body.take);
      const error = { code: "speaker_in_use", message: "", speakers: [{ name: "Kitchen", user: "anna" }] };
      return new Response(JSON.stringify({ error }), { status: 409 });
    });
    fireEvent.click(await screen.findByRole("button", { name: "Kitchen" }));
    const dialog = await screen.findByRole("dialog", { name: "Take over the speaker?" });
    expect(within(dialog).getByText("anna is listening on Kitchen right now.")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Take over" }));
    await waitFor(() => expect(takes).toEqual([false, true]));
  });
});

describe("devices panel", () => {
  it("shows where the music plays and opens from that button", async () => {
    playOnPc();
    renderWithProviders(
      <>
        <PlayerBar />
        <SidePanel />
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Playing on Chrome on Linux" }));
    const menu = await screen.findByRole("complementary", { name: "Devices" });
    const active = within(menu).getByRole("region", { name: "Current device" });
    expect(within(active).getByText("Chrome on Linux")).toBeTruthy();
    const slider = within(active).getByRole("slider") as HTMLInputElement;
    expect(slider.value).toBe("0.4");

    await within(menu).findByRole("button", { name: "iPhone" });
    expect(within(menu).getByRole("button", { name: "This device" })).toBeTruthy();
    expect(within(menu).queryByText("Second tab")).toBeNull();
    const kitchen = within(menu).getByRole("button", { name: /Kitchen/ }) as HTMLButtonElement;
    expect(kitchen.disabled).toBe(true);
    expect(within(kitchen).getByText("Not reachable")).toBeTruthy();
    expect(within(menu).getByRole("button", { name: /House/ }).textContent).toContain("Group");
    expect(within(menu).getByRole("link", { name: "Set up speakers" }).getAttribute("href")).toBe(
      "/settings/devices",
    );
  });

  it("moves the music to the chosen device", async () => {
    playOnPc();
    const transfer = vi.spyOn(playerSync, "transfer").mockResolvedValue();
    renderWithProviders(<SidePanel />);
    act(() => usePanels.setState({ panel: "devices" }));
    fireEvent.click(await screen.findByRole("button", { name: /House/ }));
    expect(transfer).toHaveBeenCalledWith({ kind: "output", id: "4" }, [], false);
    fireEvent.click(screen.getByRole("button", { name: "This device" }));
    expect(transfer).toHaveBeenLastCalledWith({ kind: "client", id: clientId }, [], false);
  });

  it("only has this device as the active one when nothing plays elsewhere", async () => {
    renderWithProviders(<SidePanel />);
    act(() => usePanels.setState({ panel: "devices" }));
    const active = screen.getByRole("region", { name: "Current device" });
    expect(within(active).getByText("This device")).toBeTruthy();
    await screen.findByRole("button", { name: "iPhone" });
    expect(screen.queryByRole("button", { name: "This device" })).toBeNull();
  });

  it("shows when a device that is asleep was last online", async () => {
    playOnPc();
    usePlayer.setState({ target: { ...pc, device_id: "device-pc" } });
    mockFetch({
      "GET /api/devices": () => [
        device({
          id: "device-phone",
          name: "iPhone",
          online: false,
          last_seen_at: new Date(Date.now() - 5 * 60_000).toISOString(),
        }),
        // The active device lost its connection a moment ago; it is shown above.
        device({ id: "device-pc", device_id: "device-pc", name: "Chrome on Linux", online: false }),
      ],
    });
    renderWithProviders(<SidePanel />);
    act(() => usePanels.setState({ panel: "devices" }));
    const phone = (await screen.findByRole("button", { name: /iPhone/ })) as HTMLButtonElement;
    expect(phone.disabled).toBe(true);
    expect(phone.textContent).toContain("Last online 5 minutes ago");
    expect(screen.queryByRole("button", { name: /Chrome on Linux/ })).toBeNull();
  });

  it("shows that the other device was asked and has not answered yet", async () => {
    playOnPc();
    usePlayer.setState({ pendingTarget: clientTarget("phone", { name: "iPhone" }) });
    renderWithProviders(
      <>
        <PlayerBar />
        <SidePanel />
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Connecting to iPhone…" }));
    expect((await screen.findByRole("button", { name: /iPhone.*Connecting/ })).textContent).toContain(
      "Connecting…",
    );
  });

  it("closes with Escape", () => {
    renderWithProviders(<SidePanel />);
    act(() => usePanels.setState({ panel: "devices" }));
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(screen.queryByRole("complementary")).toBeNull();
  });

  it("disables the volume of a device that cannot set it", () => {
    playOnPc();
    usePlayer.setState({ target: { ...pc, volume: null } });
    renderWithProviders(<PlayerBar />);
    expect((screen.getByRole("slider", { name: "Volume" }) as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Mute" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows the line in the mini player without opening the full-screen player", () => {
    playOnPc();
    const onOpen = vi.fn();
    renderWithProviders(<MiniPlayer onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("button", { name: "Playing on Chrome on Linux" }));
    expect(onOpen).not.toHaveBeenCalled();
    expect(usePanels.getState().panel).toBe("devices");
  });
});

describe("seek slider", () => {
  it("previews while dragging and seeks on release", () => {
    usePlayer.setState({ queue: [fakeTrack(1)], index: 0, positionMs: 1000, durationMs: 180000 });
    renderWithProviders(<PlayerBar />);
    const slider = screen.getByRole("slider", { name: "Seek" });
    fireEvent.input(slider, { target: { value: "90000" } });
    expect(screen.getByText("1:30")).toBeTruthy();
    expect(usePlayer.getState().positionMs).toBe(1000);
    fireEvent.change(slider);
    expect(usePlayer.getState().positionMs).toBe(90000);
  });
});

describe("notices", () => {
  it("shows a toast, in the language of the user", async () => {
    renderWithProviders(
      <>
        <PlayerNotices />
        <ToastViewport />
      </>,
    );
    act(() => usePlayer.setState({ notice: { code: "taken_over", name: "Kitchen", key: "1" } }));
    expect(await screen.findByText("Kitchen is used by someone else")).toBeTruthy();
    act(() => {
      useLocale.setState({ locale: "de" });
      usePlayer.setState({ notice: { code: "target_lost", name: "iPhone", key: "2" } });
    });
    expect(await screen.findByText("iPhone ist nicht mehr verbunden")).toBeTruthy();
  });

  it("asks for a tap when this browser refused to play", async () => {
    usePlayer.setState({ queue: [fakeTrack(1)], index: 0 });
    renderWithProviders(<PlayerNotices />);
    act(() => usePlayer.setState({ notice: { code: "play_blocked", name: null, key: "1" } }));
    const dialog = await screen.findByRole("dialog", { name: "Tap to play here" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Play here" }));
    expect(usePlayer.getState().isPlaying).toBe(true);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
