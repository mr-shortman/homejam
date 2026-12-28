/** Content of the "Devices" panel: where the music plays, its volume and where it can go. */
import { useQuery } from "@tanstack/react-query";
import { Check, Settings, Volume2 } from "lucide-react";
import { Link } from "react-router";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { clientId, deviceId, deviceType } from "../lib/device";
import { formatRelative } from "../lib/format";
import type { Device, Target } from "../lib/types";
import { useToast } from "../ui/Toast";
import { StartParty } from "../party/StartParty";
import { DEVICE_ICONS } from "./deviceIcons";
import { usePanels } from "./panelStore";
import { playerSync } from "./session";
import { useTakeSpeaker } from "./TakeSpeaker";
import { useTargetVolume, VolumeSlider } from "./sliders";
import { usePlayer } from "./store";

const messages = defineMessages({
  en: {
    active: "Current device",
    choose: "Play on another device",
    thisDevice: "This device",
    playsHere: "Plays here",
    notReachable: "Not reachable",
    lastOnline: "Last online {when}",
    connecting: "Connecting…",
    group: "Group",
    noOthers: "No other device is online.",
    setup: "Set up speakers",
    volume: "Volume of {name}",
    together: "Also play on {name}",
  },
  de: {
    active: "Aktuelles Gerät",
    choose: "Auf anderem Gerät abspielen",
    thisDevice: "Dieses Gerät",
    playsHere: "Spielt hier",
    notReachable: "Nicht erreichbar",
    lastOnline: "Zuletzt online {when}",
    connecting: "Wird verbunden …",
    group: "Gruppe",
    noOthers: "Kein anderes Gerät ist online.",
    setup: "Lautsprecher einrichten",
    volume: "Lautstärke von {name}",
    together: "Auch auf {name} abspielen",
  },
});

interface DeviceRowProps {
  type: Target["type"];
  name: string;
  hint?: string;
  disabled?: boolean;
  onSelect: () => void;
  /** Only for speakers that can play together with others: whether it plays along. */
  together?: { checked: boolean; disabled: boolean; onChange: () => void };
}

function DeviceRow({ type, name, hint, disabled = false, onSelect, together }: DeviceRowProps) {
  const t = useT(messages);
  const Icon = DEVICE_ICONS[type];
  return (
    <li className="flex items-center">
      <button
        type="button"
        disabled={disabled}
        onClick={onSelect}
        className="flex min-h-14 min-w-0 flex-1 items-center gap-3.5 rounded-2xl px-3.5 py-2 text-left hover:bg-surface-raised disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:bg-transparent"
      >
        <Icon size={20} aria-hidden="true" className="shrink-0" />
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{name}</span>
          {hint !== undefined && <span className="block text-sm text-text-muted">{hint}</span>}
        </span>
      </button>
      {together !== undefined && (
        <label className="flex size-12 shrink-0 cursor-pointer items-center justify-center rounded-2xl hover:bg-surface-raised">
          <input
            type="checkbox"
            className="size-5 accent-accent"
            aria-label={t("together", { name })}
            checked={together.checked}
            disabled={together.disabled}
            onChange={together.onChange}
          />
        </label>
      )}
    </li>
  );
}

export function DevicesPanel() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const target = usePlayer((state) => state.target);
  const pending = usePlayer((state) => state.pendingTarget);
  const showToast = useToast((state) => state.show);
  const volume = useTargetVolume();
  const devices = useQuery({
    queryKey: ["devices"],
    queryFn: () => api.get<Device[]>("/api/devices"),
    staleTime: 0,
  });

  const { ask, dialog } = useTakeSpeaker((error) => showToast(errorMessage(error, locale)));

  function choose(kind: Target["kind"], id: string, others: string[] = []) {
    ask((take) => playerSync.transfer({ kind, id }, others, take));
  }

  const here = target?.kind === "client" && target.id === clientId;
  const all = devices.data ?? [];
  const isActive = (device: Device) => device.kind === target?.kind && device.id === target.id;
  const speakers = target?.kind === "output" ? (target.speakers?.map(({ id }) => id) ?? [target.id]) : [];
  const isPlaying = (device: Device) => device.kind === "output" && speakers.includes(device.id);
  /** The speakers that can play together with this one; those that are away only count while they play. */
  const mates = (device: Device) =>
    device.group_key == null
      ? []
      : all.filter((other) => other.group_key === device.group_key && (other.online || isPlaying(other)));
  const others = all.filter(
    (device) =>
      // One of several speakers stays in the list with its checkbox, also when it plays.
      (!isActive(device) || mates(device).length > 1) &&
      !(device.kind === "client" && (device.id === clientId || device.device_id === deviceId)) &&
      // The active device for the short time in which it lost its connection.
      !(device.kind === "client" && !device.online && device.device_id === target?.device_id),
  );

  function hint(device: Device): string | undefined {
    if (device.kind === pending?.kind && device.id === pending.id) return t("connecting");
    if (device.last_seen_at !== null && !device.online) {
      return t("lastOnline", { when: formatRelative(device.last_seen_at, locale) });
    }
    if (!device.online) return t("notReachable");
    return device.is_group ? t("group") : undefined;
  }

  function together(device: Device): DeviceRowProps["together"] {
    const group = mates(device);
    if (group.length < 2 || !group.includes(device)) return undefined;
    const checked = isPlaying(device);
    const rest = group.filter((other) => isPlaying(other) && other.id !== device.id);
    return {
      checked,
      // The last one stays: the music has to play somewhere.
      disabled: checked && rest.length === 0,
      onChange: () => {
        const [first, ...more] = checked ? rest : [...rest, device];
        if (first !== undefined) {
          choose(
            "output",
            first.id,
            more.map((other) => other.id),
          );
        }
      },
    };
  }

  const activeName = target === null || here ? t("thisDevice") : target.name;
  const ActiveIcon = DEVICE_ICONS[target?.type ?? deviceType()];

  return (
    <>
      <section aria-label={t("active")}>
        <div className="hero rounded-2xl px-3.5 py-3">
          <div className="flex items-center gap-3.5">
            <ActiveIcon size={20} aria-hidden="true" className="shrink-0" />
            <div className="min-w-0 flex-1">
              <div className="truncate font-semibold">{activeName}</div>
              <div className="text-sm text-text-muted">{t("playsHere")}</div>
            </div>
            <Check size={20} aria-hidden="true" className="shrink-0" />
          </div>
          <div className="mt-2 flex items-center gap-3.5">
            <Volume2 size={20} aria-hidden="true" className="shrink-0" />
            <VolumeSlider label={t("volume", { name: activeName })} className="w-full" />
            <span className="min-w-6 text-right text-sm tabular-nums">
              {volume === null ? "–" : Math.round(volume * 100)}
            </span>
          </div>
        </div>
      </section>

      <section className="mt-4">
        <h3 className="px-3.5 text-sm text-text-muted">{t("choose")}</h3>
        {devices.isError && (
          <p className="px-3.5 py-2 text-sm text-danger">{errorMessage(devices.error, locale)}</p>
        )}
        <ul className="mt-1">
          {target !== null && !here && (
            <DeviceRow type={deviceType()} name={t("thisDevice")} onSelect={() => choose("client", clientId)} />
          )}
          {others.map((device) => (
            <DeviceRow
              key={`${device.kind}-${device.id}`}
              type={device.type}
              name={device.name}
              hint={hint(device)}
              disabled={!device.online}
              onSelect={() => choose(device.kind, device.id)}
              together={together(device)}
            />
          ))}
        </ul>
        {devices.data && others.length === 0 && (
          <p className="px-3.5 py-2 text-sm text-text-muted">{t("noOthers")}</p>
        )}
      </section>

      <StartParty />
      {dialog}

      <Link
        to="/settings/devices"
        onClick={() => {
          // The settings lie below the full-screen player, and on phones below the sheet.
          if (window.innerWidth < 768 || usePanels.getState().fullOpen) usePanels.getState().setFullOpen(false);
        }}
        className="mt-2 flex min-h-12 items-center gap-3.5 rounded-2xl px-3.5 text-text-muted hover:bg-surface-raised hover:text-text"
      >
        <Settings size={20} aria-hidden="true" />
        {t("setup")}
      </Link>
    </>
  );
}
