/** Settings → Playback: how often the smart shuffle adds a song. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Me } from "../lib/types";
import { SettingRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    title: "Smart Shuffle",
    hint: "Press shuffle twice in a playlist or in your liked songs: songs of your library that go with it are mixed in. That needs songs whose sound has been analyzed.",
    length: "Songs until the next suggestion",
    every: "A suggestion after every {count} songs",
    everyOne: "A suggestion after every song",
  },
  de: {
    title: "Smart Shuffle",
    hint: "Drück in einer Playlist oder in den Lieblingssongs zweimal auf Zufallswiedergabe: Passende Titel aus deiner Bibliothek werden dazugemischt. Das geht nur mit Titeln, deren Klang analysiert ist.",
    length: "Titel bis zum nächsten Vorschlag",
    every: "Alle {count} Titel ein Vorschlag",
    everyOne: "Nach jedem Titel ein Vorschlag",
  },
});

const MAX_EVERY = 10;

export function SmartShuffleSetting({ user }: { user: Me }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const { mutate, ...save } = useMutation({
    mutationFn: (every: number) => api.patch<Me>("/api/me", { smart_shuffle_every: every }),
    onSuccess: (me) => queryClient.setQueryData(["me"], me),
  });
  const [dragged, setDragged] = useState<number | null>(null);
  const every = dragged ?? (save.isPending ? save.variables : user.smart_shuffle_every);
  const text = every === 1 ? t("everyOne") : t("every", { count: every });

  const slider = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const element = slider.current;
    if (!element) return;
    // React's onChange is the native "input" event; the native "change" event comes on release.
    function onRelease() {
      setDragged(null);
      if (element) mutate(Number(element.value));
    }
    element.addEventListener("change", onRelease);
    return () => element.removeEventListener("change", onRelease);
  }, [mutate]);

  return (
    <SettingRow
      title={t("title")}
      hint={t("hint")}
      error={save.isError ? errorMessage(save.error, locale) : null}
      below={
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <input
            ref={slider}
            type="range"
            aria-label={t("length")}
            aria-valuetext={text}
            min={1}
            max={MAX_EVERY}
            step={1}
            value={every}
            onInput={(event) => setDragged(Number(event.currentTarget.value))}
            onChange={() => {}}
            style={{ "--fill": `${((every - 1) / (MAX_EVERY - 1)) * 100}%` } as CSSProperties}
            className="slider flex-1 basis-48"
          />
          <span aria-hidden="true" className="min-w-52 text-sm text-text-muted">
            {text}
          </span>
        </div>
      }
    />
  );
}
