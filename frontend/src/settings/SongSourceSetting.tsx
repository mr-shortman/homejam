/** Settings → Playback: from where this device gets its songs first. Only shown when a node sends songs. */
import { useQuery } from "@tanstack/react-query";
import { defineMessages, useT } from "../i18n";
import { api } from "../lib/api";
import type { SongNode } from "../lib/types";
import { chooseSongSource, useSongSource, type SongSource } from "../player/direct";

const messages = defineMessages({
  en: {
    title: "Songs come first from",
    hint: "Only on this device, from the next song on. When this source is gone, full or does not have a song, another one steps in. Private songs always come from the main server.",
    auto: "Automatic",
    server: "Main server",
    away: "{name} (not reachable now)",
  },
  de: {
    title: "Songs kommen zuerst von",
    hint: "Nur auf diesem Gerät, ab dem nächsten Song. Ist diese Quelle weg, voll oder hat sie einen Song nicht, springt eine andere ein. Private Songs kommen immer vom Hauptserver.",
    auto: "Automatisch",
    server: "Hauptserver",
    away: "{name} (gerade nicht erreichbar)",
  },
});

export function SongSourceSetting() {
  const t = useT(messages);
  const source = useSongSource((state) => state.source);
  const { data: nodes = [] } = useQuery({
    queryKey: ["song-nodes"],
    queryFn: () => api.get<SongNode[]>("/api/nodes/listening"),
  });
  if (nodes.length === 0) return null;
  // The node may have been removed meanwhile.
  const known = source === "server" || nodes.some((node) => String(node.id) === source);

  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-base font-semibold">
          <label htmlFor="settings-song-source">{t("title")}</label>
        </h2>
        <p id="settings-song-source-hint" className="mt-0.5 text-sm text-text-muted">
          {t("hint")}
        </p>
      </div>
      <select
        id="settings-song-source"
        className="field max-w-xs"
        aria-describedby="settings-song-source-hint"
        value={known ? source : "auto"}
        onChange={(event) => chooseSongSource(event.target.value as SongSource)}
      >
        <option value="auto">{t("auto")}</option>
        <option value="server">{t("server")}</option>
        {nodes.map((node) => (
          <option key={node.id} value={node.id}>
            {node.ready ? node.name : t("away", { name: node.name })}
          </option>
        ))}
      </select>
    </section>
  );
}
