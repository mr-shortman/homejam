/** Imports a file: choose it, see what is in it, take what is wanted. */
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { Link } from "react-router";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { PrivateSwitch, usePrivateImport } from "../import/PrivateSwitch";
import { ProgressBar } from "../import/ProgressBar";
import { api } from "../lib/api";
import { formatBytes } from "../lib/format";
import type { ExchangeFormat, ExchangeImport, ExchangePreview, ExchangeResult, ExchangeWays } from "../lib/types";
import { Button } from "../ui/Button";
import { Spinner } from "../ui/Spinner";
import { Tick } from "./ExchangeSection";
import { useExchangeUpload } from "./upload";

const messages = defineMessages({
  en: {
    title: "Import",
    hint: "Playlists, liked songs and what you heard, from Homejam or from another app. You see what is in the file before anything is added.",
    formats:
      "Homejam, M3U, CSV (Exportify, TuneMyMusic, Soundiiz), XSPF, JSPF, rekordbox, iTunes and Apple Music (XML), your data from Spotify and Google Takeout, ListenBrainz and Last.fm. ZIP archives with several files work as well.",
    choose: "Choose a file",
    sending: "Sending {name}: {sent} of {size}",
    reading: "Reading {name}…",
    adding: "Adding songs: {done} of {total}",
    addingLists: "Adding…",
    interrupted: "The upload of {name} was interrupted.",
    failed: "{name} could not be imported.",
    cancel: "Cancel",
    other: "Another file",
    found: "{name} · {format}",
    playlists: "Playlists",
    all: "All",
    none: "None",
    exists: "goes into your playlist",
    goesInto: "goes into your playlist “{name}”",
    songs: "{count} songs",
    oneSong: "1 song",
    known: "{count} in the library",
    audio: "{count} with audio in the file",
    load: "{count} to download",
    search: "{count} to search for",
    lost: "{count} without a name",
    more: "And also",
    likes: "Liked songs",
    others: "Songs that are in none of these lists",
    plays: "What you heard",
    playsHint: "{count} plays, {known} of them of songs in the library. The others count for your mixes and suggestions as well.",
    albums: "Favorite albums",
    albumsHint: "{count}. Only those that are in the library",
    artists: "Favorite artists",
    artistsHint: "{count}. Homejam downloads what they release from now on",
    settings: "Settings",
    settingsHint: "Colors, language and playback. They replace the ones you have now",
    radio: "What your radios have learned",
    sameName: "Playlists you have already",
    merge: "Add the songs to them",
    separate: "Make new ones",
    searchHint: "Songs that Homejam looks for on YouTube Music: {count}. You check the matches before they are downloaded.",
    start: "Import",
    done: "Imported",
    loading: "New songs that are loading: {count}",
    madePlaylists: "New playlists: {count}",
    extended: "Playlists with new songs: {count}",
    addedLikes: "Liked songs: {count}",
    addedPlays: "Plays: {count}",
    leftPlays: "Plays of songs that are not in the library: {count}. They only count for your mixes and suggestions",
    addedAlbums: "Favorite albums: {count}",
    leftAlbums: "Albums left out, because they are not in the library: {count}",
    addedArtists: "Favorite artists: {count}",
    addedSettings: "Settings taken over",
    lostSongs: "Songs that could not be recognized: {count}",
    nothing: "Everything was there already.",
    reviewSongs: "Songs that are being searched for: {count}. Check the matches, then they join their playlists.",
    review: "Check matches",
    openPlaylist: "Open playlist",
    downloads: "Downloads",
    explore: "See your mixes",
    mixed: "several formats",
    spotify: "your data from Spotify",
    takeout: "Google Takeout",
  },
  de: {
    title: "Importieren",
    hint: "Playlists, Lieblingssongs und dein Hörverlauf, aus Homejam oder einer anderen App. Du siehst, was in der Datei steckt, bevor etwas hinzukommt.",
    formats:
      "Homejam, M3U, CSV (Exportify, TuneMyMusic, Soundiiz), XSPF, JSPF, rekordbox, iTunes und Apple Music (XML), deine Daten von Spotify und Google Takeout, ListenBrainz und Last.fm. Auch ZIP-Archive mit mehreren Dateien.",
    choose: "Datei auswählen",
    sending: "{name} wird gesendet: {sent} von {size}",
    reading: "{name} wird gelesen…",
    adding: "Songs werden hinzugefügt: {done} von {total}",
    addingLists: "Wird hinzugefügt…",
    interrupted: "Das Hochladen von {name} wurde unterbrochen.",
    failed: "{name} konnte nicht importiert werden.",
    cancel: "Abbrechen",
    other: "Andere Datei",
    found: "{name} · {format}",
    playlists: "Playlists",
    all: "Alle",
    none: "Keine",
    exists: "kommt in deine Playlist",
    goesInto: "kommt in deine Playlist „{name}“",
    songs: "{count} Songs",
    oneSong: "1 Song",
    known: "{count} in der Bibliothek",
    audio: "{count} mit Audio in der Datei",
    load: "{count} zum Laden",
    search: "{count} zum Suchen",
    lost: "{count} ohne Namen",
    more: "Und außerdem",
    likes: "Lieblingssongs",
    others: "Songs, die in keiner dieser Listen sind",
    plays: "Hörverlauf",
    playsHint: "{count} Wiedergaben, davon {known} von Songs in der Bibliothek. Auch die anderen zählen für deine Mixe und Vorschläge.",
    albums: "Lieblingsalben",
    albumsHint: "{count}. Nur die, die in der Bibliothek sind",
    artists: "Lieblingskünstler",
    artistsHint: "{count}. Homejam lädt, was sie ab jetzt veröffentlichen",
    settings: "Einstellungen",
    settingsHint: "Farben, Sprache und Wiedergabe. Sie ersetzen deine jetzigen",
    radio: "Was deine Radios gelernt haben",
    sameName: "Playlists, die du schon hast",
    merge: "Songs dort hinzufügen",
    separate: "Neue anlegen",
    searchHint: "Songs, die Homejam auf YouTube Music sucht: {count}. Du prüfst die Treffer, bevor sie geladen werden.",
    start: "Importieren",
    done: "Importiert",
    loading: "Neue Songs, die gerade laden: {count}",
    madePlaylists: "Neue Playlists: {count}",
    extended: "Playlists mit neuen Songs: {count}",
    addedLikes: "Lieblingssongs: {count}",
    addedPlays: "Wiedergaben: {count}",
    leftPlays: "Wiedergaben von Songs, die nicht in der Bibliothek sind: {count}. Sie zählen nur für deine Mixe und Vorschläge",
    addedAlbums: "Lieblingsalben: {count}",
    leftAlbums: "Weggelassene Alben, weil sie nicht in der Bibliothek sind: {count}",
    addedArtists: "Lieblingskünstler: {count}",
    addedSettings: "Einstellungen übernommen",
    lostSongs: "Songs, die nicht zu erkennen waren: {count}",
    nothing: "Es war schon alles da.",
    reviewSongs: "Songs, die gerade gesucht werden: {count}. Prüfe die Treffer, dann kommen sie in ihre Playlists.",
    review: "Treffer prüfen",
    openPlaylist: "Playlist öffnen",
    explore: "Deine Mixe ansehen",
    downloads: "Downloads",
    mixed: "mehrere Formate",
    spotify: "deine Daten von Spotify",
    takeout: "Google Takeout",
  },
});

type Translate = ReturnType<typeof useT<(typeof messages)["en"]>>;

const FORMAT_NAMES: Partial<Record<ExchangeFormat, string>> = {
  homejam: "Homejam",
  m3u: "M3U",
  csv: "CSV",
  xspf: "XSPF",
  jspf: "JSPF",
  rekordbox: "rekordbox",
  itunes: "iTunes",
  listenbrainz: "ListenBrainz",
  lastfm: "Last.fm",
};

const ACCEPT =
  ".homejam,.zip,.m3u,.m3u8,.csv,.tsv,.txt,.xspf,.jspf,.json,.jsonl,.xml,.log,application/zip,application/json,text/csv,text/xml";
const KEY = ["exchange-import"] as const;
const POLL_MS = 1000;

function useExchangeImport() {
  return useQuery({
    queryKey: KEY,
    queryFn: () => api.getFresh<ExchangeImport | null>("/api/exchange/import"),
    refetchInterval: ({ state }) =>
      state.data?.status === "reading" || state.data?.status === "adding" ? POLL_MS : false,
  });
}

function songCount(t: Translate, count: number): string {
  return count === 1 ? t("oneSong") : t("songs", { count });
}

function waysText(t: Translate, ways: ExchangeWays): string {
  return (["known", "audio", "load", "search", "lost"] as const)
    .filter((way) => (ways[way] ?? 0) > 0)
    .map((way) => t(way, { count: ways[way] ?? 0 }))
    .join(" · ");
}

export function ImportCard() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const upload = useExchangeUpload();
  const query = useExchangeImport();
  const setState = (state: ExchangeImport | null) => queryClient.setQueryData(KEY, state);

  const discard = useMutation({
    mutationFn: () => {
      upload.cancel();
      return api.delete<void>("/api/exchange/import");
    },
    onSuccess: () => setState(null),
  });

  function choose(file: File | undefined) {
    if (file !== undefined) void upload.start(file, setState);
  }

  const state = query.data ?? null;
  const isSending = upload.name !== null;
  const name = state?.name ?? "";
  const canChoose = !isSending && (state === null || state.status === "failed" || state.status === "receiving");
  const discardButton = (label: string) => (
    <Button size="sm" disabled={discard.isPending} onClick={() => discard.mutate()}>
      {label}
    </Button>
  );

  return (
    <section className="space-y-4">
      <div>
        <h2>{t("title")}</h2>
        <p className="mt-0.5 text-sm text-text-muted">{t("hint")}</p>
      </div>
      {query.isPending && <Spinner />}
      {!isSending && state?.status === "receiving" && <p className="text-sm">{t("interrupted", { name })}</p>}
      {!isSending && state?.status === "failed" && (
        <p role="alert" className="text-sm text-danger">
          {t("failed", { name })} {errorMessage(state.error_code ?? "unknown_error", locale)}
        </p>
      )}
      {canChoose && !query.isPending && (
        <>
          <Button variant="primary" onClick={() => input.current?.click()}>
            <FileUp size={18} aria-hidden="true" />
            {t("choose")}
          </Button>
          <p className="text-sm text-text-muted">{t("formats")}</p>
        </>
      )}
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        className="hidden"
        aria-label={t("choose")}
        onChange={(event) => {
          choose(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      {isSending && (
        <div className="card space-y-3">
          <p className="wrap-anywhere">
            {t("sending", {
              name: upload.name ?? "",
              sent: formatBytes(upload.sent, locale),
              size: formatBytes(upload.size, locale),
            })}
          </p>
          <ProgressBar value={upload.size > 0 ? upload.sent / upload.size : 0} />
          {discardButton(t("cancel"))}
        </div>
      )}
      {!isSending && (state?.status === "reading" || state?.status === "adding") && (
        <div className="card space-y-3" role="status">
          <p className="wrap-anywhere">
            {state.status === "reading"
              ? t("reading", { name })
              : state.total > 0
                ? t("adding", { done: state.done, total: state.total })
                : t("addingLists")}
          </p>
          <ProgressBar value={state.total > 0 ? state.done / state.total : 0} />
        </div>
      )}
      {!isSending && state?.status === "ready" && state.preview !== null && (
        <Choices
          key={state.id}
          state={state}
          preview={state.preview}
          onStarted={setState}
          discardButton={discardButton(t("other"))}
        />
      )}
      {!isSending && state?.status === "done" && state.result !== null && (
        <Done result={state.result} discardButton={discardButton(t("other"))} />
      )}
      {[upload.error, discard.error, query.error].map(
        (error, index) =>
          error !== null &&
          error !== undefined && (
            <p key={index} role="alert" className="text-sm text-danger">
              {errorMessage(error, locale)}
            </p>
          ),
      )}
    </section>
  );
}

type Part = "likes" | "others" | "plays" | "albums" | "artists" | "radio" | "settings";

/** What is ticked at the beginning. From another app nobody expects downloads of new releases or thousands of songs
 * that are only in its library, and settings are never replaced without a click. */
function firstParts(preview: ExchangePreview, format: ExchangeFormat | null): Set<Part> {
  const isOwn = format === "homejam";
  const wanted: Array<[Part, boolean]> = [
    ["likes", preview.likes > 0],
    ["plays", preview.plays > 0],
    ["albums", preview.albums > 0],
    ["artists", isOwn && preview.artists > 0],
    ["radio", preview.radio > 0],
    ["others", preview.others > 0 && (isOwn || preview.lists.length + preview.likes === 0)],
  ];
  return new Set(wanted.filter(([, take]) => take).map(([part]) => part));
}

function Choices({
  state,
  preview,
  onStarted,
  discardButton,
}: {
  state: ExchangeImport;
  preview: ExchangePreview;
  onStarted: (state: ExchangeImport) => void;
  discardButton: React.ReactNode;
}) {
  const t = useT(messages);
  const locale = useLocale((store) => store.locale);
  const isPrivate = usePrivateImport();
  const [lists, setLists] = useState(() => new Set(preview.lists.map((item) => item.index)));
  const [parts, setParts] = useState(() => firstParts(preview, state.format));
  const [sameName, setSameName] = useState<"merge" | "new">("merge");
  const start = useMutation({
    mutationFn: () =>
      api.post<ExchangeImport>(`/api/exchange/import/${state.id}/add`, {
        lists: preview.lists.filter((item) => lists.has(item.index)).map((item) => item.index),
        ...Object.fromEntries([...parts].map((part) => [part, true])),
        private: isPrivate ?? null,
        same_name: sameName,
      }),
    onSuccess: onStarted,
  });

  const chosen = preview.lists.filter((item) => lists.has(item.index));
  const toSearch = [
    ...chosen.map((item) => item.ways),
    ...(parts.has("likes") ? [preview.likes_ways] : []),
    ...(parts.has("others") ? [preview.others_ways] : []),
  ].reduce((sum, ways) => sum + (ways.search ?? 0), 0);
  const format = state.format ?? "mixed";
  const formatName =
    FORMAT_NAMES[format] ?? t(format === "spotify" || format === "takeout" ? format : "mixed");

  function part(name: Part, label: string, hint?: string) {
    return (
      <Tick
        label={label}
        {...(hint === undefined ? {} : { hint })}
        checked={parts.has(name)}
        onChange={(checked) => {
          const next = new Set(parts);
          if (checked) next.add(name);
          else next.delete(name);
          setParts(next);
        }}
      />
    );
  }

  const hasMore =
    preview.likes + preview.others + preview.plays + preview.albums + preview.artists + preview.radio > 0 ||
    preview.settings;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="min-w-0 font-semibold wrap-anywhere">{t("found", { name: state.name, format: formatName })}</p>
        {discardButton}
      </div>
      {preview.lists.length > 0 && (
        <div>
          <div className="flex items-center justify-between gap-3">
            <h3 className="font-semibold">{t("playlists")}</h3>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setLists(new Set(lists.size > 0 ? [] : preview.lists.map((item) => item.index)))}
            >
              {lists.size > 0 ? t("none") : t("all")}
            </Button>
          </div>
          <div className="-mx-3 max-h-96 overflow-y-auto">
            {preview.lists.map((item) => (
              <Tick
                key={item.index}
                label={item.name}
                hint={[
                  songCount(t, item.songs),
                  ...(item.target !== null && sameName === "merge"
                    ? [item.target === item.name ? t("exists") : t("goesInto", { name: item.target })]
                    : []),
                  waysText(t, item.ways),
                ].join(" · ")}
                checked={lists.has(item.index)}
                onChange={(checked) => {
                  const next = new Set(lists);
                  if (checked) next.add(item.index);
                  else next.delete(item.index);
                  setLists(next);
                }}
              />
            ))}
          </div>
        </div>
      )}
      {chosen.some((item) => item.target !== null) && (
        <fieldset>
          <legend className="text-sm text-text-muted">{t("sameName")}</legend>
          {(["merge", "new"] as const).map((value) => (
            <label key={value} className="flex min-h-11 items-center gap-3 text-sm font-medium">
              <input
                type="radio"
                name="exchange-same-name"
                checked={sameName === value}
                onChange={() => setSameName(value)}
              />
              {value === "merge" ? t("merge") : t("separate")}
            </label>
          ))}
        </fieldset>
      )}
      {hasMore && (
        <div>
          {preview.lists.length > 0 && <h3 className="font-semibold">{t("more")}</h3>}
          <div className="-mx-3">
            {preview.likes > 0 &&
              part(
                "likes",
                t("likes"),
                `${songCount(t, preview.likes)} · ${waysText(t, preview.likes_ways)}`,
              )}
            {preview.others > 0 &&
              part(
                "others",
                t("others"),
                `${songCount(t, preview.others)} · ${waysText(t, preview.others_ways)}`,
              )}
            {preview.plays > 0 &&
              part("plays", t("plays"), t("playsHint", { count: preview.plays, known: preview.plays_known }))}
            {preview.albums > 0 && part("albums", t("albums"), t("albumsHint", { count: preview.albums }))}
            {preview.artists > 0 && part("artists", t("artists"), t("artistsHint", { count: preview.artists }))}
            {preview.radio > 0 && part("radio", t("radio"))}
            {preview.settings && part("settings", t("settings"), t("settingsHint"))}
          </div>
        </div>
      )}
      {toSearch > 0 && <p className="text-sm text-text-muted">{t("searchHint", { count: toSearch })}</p>}
      {start.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(start.error, locale)}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          disabled={start.isPending || (lists.size === 0 && parts.size === 0)}
          onClick={() => start.mutate()}
        >
          {t("start")}
        </Button>
        <PrivateSwitch />
      </div>
    </div>
  );
}

function Done({ result, discardButton }: { result: ExchangeResult; discardButton: React.ReactNode }) {
  const t = useT(messages);
  const lines = (
    [
      ["madePlaylists", result.playlists],
      ["extended", result.extended],
      ["loading", result.songs],
      ["addedLikes", result.likes],
      ["addedPlays", result.plays],
      ["leftPlays", result.plays_left_out],
      ["addedAlbums", result.albums],
      ["leftAlbums", result.albums_left_out],
      ["addedArtists", result.artists],
      ["lostSongs", result.lost],
    ] as const
  ).filter(([, count]) => count > 0);
  const isNothing = lines.length === 0 && !result.settings && result.review === 0;
  return (
    <div className="card space-y-4" role="status">
      <p className="font-semibold">{t("done")}</p>
      <ul className="space-y-1 text-sm">
        {lines.map(([key, count]) => (
          <li key={key}>{t(key, { count })}</li>
        ))}
        {result.settings && <li>{t("addedSettings")}</li>}
        {isNothing && <li>{t("nothing")}</li>}
      </ul>
      {result.review > 0 && <p className="text-sm">{t("reviewSongs", { count: result.review })}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {result.review_id !== null && (
          <Link
            to={`/import/spotify/${result.review_id}`}
            className="chip bg-accent! font-semibold text-on-accent!"
          >
            {t("review")}
          </Link>
        )}
        {result.playlist_id !== null && (
          <Link to={`/playlists/${result.playlist_id}`} className="chip">
            {t("openPlaylist")}
          </Link>
        )}
        {result.songs_heard > 0 && (
          <Link to="/explore" className="chip">
            {t("explore")}
          </Link>
        )}
        {result.songs > 0 && (
          <Link to="/import" className="chip">
            {t("downloads")}
          </Link>
        )}
        {discardButton}
      </div>
    </div>
  );
}
