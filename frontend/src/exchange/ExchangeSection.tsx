/** Settings → Import and export. */
import { useSearchParams } from "react-router";
import { defineMessages, useT } from "../i18n";
import { useConnection } from "../lib/connection";
import { ExportCard } from "./ExportCard";
import { ImportCard } from "./ImportCard";

const messages = defineMessages({
  en: { offline: "This needs a connection to the server." },
  de: { offline: "Dafür braucht es eine Verbindung zum Server." },
});

export function ExchangeSection() {
  const t = useT(messages);
  const online = useConnection((state) => state.online);
  const [params] = useSearchParams();
  const playlist = Number(params.get("playlist"));
  const playlistId = Number.isSafeInteger(playlist) && playlist > 0 ? playlist : null;
  if (!online) return <p className="text-text-muted">{t("offline")}</p>;
  // Whoever comes from a playlist wants to export it.
  return playlistId === null ? (
    <>
      <ImportCard />
      <ExportCard playlistId={null} />
    </>
  ) : (
    <>
      <ExportCard key={playlistId} playlistId={playlistId} />
      <ImportCard />
    </>
  );
}

/** A line that is ticked, with a second one that says what it means. */
export function Tick({
  label,
  hint,
  checked,
  disabled = false,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-2xl px-3 py-1.5 hover:bg-surface-raised">
      <input
        type="checkbox"
        className="size-5 shrink-0"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium">{label}</span>
        {hint !== undefined && <span className="block text-sm text-text-muted">{hint}</span>}
      </span>
    </label>
  );
}
