import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { DiscRelease, FoundRelease } from "../lib/types";
import { Button } from "../ui/Button";
import { Spinner } from "../ui/Spinner";

const messages = defineMessages({
  en: {
    label: "Album, artist or barcode",
    search: "Search",
    nothing: "Nothing found with as many songs as this CD ({count}). Try fewer words or the barcode.",
    barcode: "Barcode {barcode}",
  },
  de: {
    label: "Album, Künstler oder Barcode",
    search: "Suchen",
    nothing: "Nichts mit so vielen Songs wie auf dieser CD gefunden ({count}). Versuch es mit weniger Wörtern oder dem Barcode.",
    barcode: "Barcode {barcode}",
  },
});

interface DiscSearchProps {
  /** How many songs the disc has: only editions with as many are found. */
  count: number;
  /** The discs of the chosen edition that fit, at least one. */
  onPick: (releases: DiscRelease[]) => void;
}

/** Looks for the album on MusicBrainz by what is printed on the case, for a disc whose ID nobody has entered there. */
export function DiscSearch({ count, onPick }: DiscSearchProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const [text, setText] = useState("");
  const search = useMutation({
    mutationFn: (wanted: string) =>
      api.get<FoundRelease[]>(`/api/cds/search?text=${encodeURIComponent(wanted)}&tracks=${count}`),
  });
  const pick = useMutation({
    mutationFn: (id: string) => api.get<DiscRelease[]>(`/api/cds/releases/${id}?tracks=${count}`),
    onSuccess: (releases) => {
      if (releases.length > 0) onPick(releases);
    },
  });
  const busy = search.isPending || pick.isPending;
  const error = pick.error ?? search.error;

  function handleSearch(): void {
    const wanted = text.trim();
    if (wanted === "" || busy) return;
    pick.reset();
    search.mutate(wanted);
  }

  return (
    <div className="space-y-3">
      <form
        role="search"
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          handleSearch();
        }}
      >
        <label className="block min-w-48 flex-1 text-sm font-medium">
          {t("label")}
          <input
            type="search"
            className="field mt-1.5"
            maxLength={200}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <Button type="submit" disabled={text.trim() === "" || busy}>
          {search.isPending ? <Spinner /> : <Search size={18} aria-hidden="true" />}
          {t("search")}
        </Button>
      </form>
      {error !== null && (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(error, locale)}
        </p>
      )}
      {(search.data?.length === 0 || pick.data?.length === 0) && (
        <p role="status" className="text-sm text-text-muted">
          {t("nothing", { count })}
        </p>
      )}
      {search.data !== undefined && search.data.length > 0 && (
        <ul className="max-h-80 divide-y divide-surface-hover/60 overflow-y-auto">
          {search.data.map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                disabled={busy}
                className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-surface-hover disabled:opacity-60"
                onClick={() => pick.mutate(entry.id)}
              >
                <span className="min-w-0 flex-1 wrap-anywhere">
                  <span className="block font-medium">{[entry.title, entry.artist].filter(Boolean).join(" · ")}</span>
                  <span className="block text-text-muted">
                    {[
                      entry.date,
                      entry.country,
                      entry.format,
                      entry.disambiguation,
                      entry.barcode && t("barcode", { barcode: entry.barcode }),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
                {pick.isPending && pick.variables === entry.id && <Spinner />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
