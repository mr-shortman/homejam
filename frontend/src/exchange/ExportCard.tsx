/** Makes a file of playlists, liked songs and more, for another Homejam or for other apps. */
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatBytes } from "../lib/format";
import type { ExchangeExport, Playlist } from "../lib/types";
import { Button } from "../ui/Button";
import { Chips } from "../ui/Chips";
import { Spinner } from "../ui/Spinner";
import { Tick } from "./ExchangeSection";

const messages = defineMessages({
  en: {
    title: "Export",
    hint: "Your music and your lists as a file. Songs that others keep private are never in it.",
    format: "Format",
    homejamHint: "Everything, for this or another Homejam. A ZIP archive with readable texts in it.",
    m3uHint: "Playlists for VLC, car radios and most players.",
    csvHint: "Playlists as tables, for TuneMyMusic, Soundiiz and spreadsheets.",
    xspfHint: "Playlists with addresses and lengths, for VLC and other open players.",
    jspfHint: "Playlists for ListenBrainz.",
    rekordboxHint: "Songs and playlists for DJ software. In rekordbox: Preferences → Advanced → rekordbox xml.",
    itunesHint: "Songs and playlists for iTunes and Music on the Mac: File → Library → Import Playlist. Many DJ programs read it as well.",
    listenbrainzHint: "What you heard, for the import page of ListenBrainz.",
    lastfmHint: "What you heard as a table, as programs for Last.fm know it.",
    scrobblerHint: "What you heard as .scrobbler.log, for tools that send plays to Last.fm.",
    playlists: "Playlists",
    all: "All",
    none: "None",
    noPlaylists: "You have no playlists yet.",
    songs: "{count} songs",
    oneSong: "1 song",
    likes: "Liked songs",
    plays: "What you heard",
    favorites: "Favorite albums and artists",
    settings: "Settings and what your radios have learned",
    more: "Songs that are in no list",
    lists: "None",
    own: "Those I added",
    library: "The whole library",
    others: "Other songs",
    audio: "Audio",
    without: "Without",
    aac: "AAC, small",
    best: "Best quality",
    withoutHint: "The other server downloads the songs again. Songs you uploaded yourself are missing there.",
    withoutHintOther: "The file names the songs. The other app has to have them.",
    audioHint: "The songs are in the file. That can take a while and a lot of space.",
    folder: "Folder on your computer",
    folderHint: "Where you will unpack the archive. The program looks for the songs there.",
    export: "Export",
    started: "{name} is being downloaded, about {size}.",
    again: "Download again",
    retry: "Try again",
  },
  de: {
    title: "Exportieren",
    hint: "Deine Musik und deine Listen als Datei. Songs, die andere privat halten, sind nie dabei.",
    format: "Format",
    homejamHint: "Alles, für dieses oder ein anderes Homejam. Ein ZIP-Archiv mit lesbaren Texten darin.",
    m3uHint: "Playlists für VLC, Autoradios und die meisten Player.",
    csvHint: "Playlists als Tabellen, für TuneMyMusic, Soundiiz und Tabellenprogramme.",
    xspfHint: "Playlists mit Adressen und Längen, für VLC und andere offene Player.",
    jspfHint: "Playlists für ListenBrainz.",
    rekordboxHint: "Songs und Playlists für DJ-Software. In rekordbox: Voreinstellungen → Erweitert → rekordbox xml.",
    itunesHint: "Songs und Playlists für iTunes und Musik auf dem Mac: Ablage → Mediathek → Playlist importieren. Viele DJ-Programme lesen es auch.",
    listenbrainzHint: "Dein Hörverlauf für die Import-Seite von ListenBrainz.",
    lastfmHint: "Dein Hörverlauf als Tabelle, wie Programme für Last.fm sie kennen.",
    scrobblerHint: "Dein Hörverlauf als .scrobbler.log, für Werkzeuge, die Wiedergaben an Last.fm senden.",
    playlists: "Playlists",
    all: "Alle",
    none: "Keine",
    noPlaylists: "Du hast noch keine Playlists.",
    songs: "{count} Songs",
    oneSong: "1 Song",
    likes: "Lieblingssongs",
    plays: "Hörverlauf",
    favorites: "Lieblingsalben und Lieblingskünstler",
    settings: "Einstellungen und was deine Radios gelernt haben",
    more: "Songs, die in keiner Liste sind",
    lists: "Keine",
    own: "Die ich hinzugefügt habe",
    library: "Die ganze Bibliothek",
    others: "Weitere Songs",
    audio: "Audio",
    without: "Ohne",
    aac: "AAC, klein",
    best: "Beste Qualität",
    withoutHint: "Der andere Server lädt die Songs neu. Selbst hochgeladene Songs fehlen dort.",
    withoutHintOther: "Die Datei nennt die Songs. Die andere App muss sie haben.",
    audioHint: "Die Songs stecken in der Datei. Das kann dauern und viel Platz brauchen.",
    folder: "Ordner auf deinem Computer",
    folderHint: "Wo du das Archiv entpacken wirst. Dort sucht das Programm die Songs.",
    export: "Exportieren",
    started: "{name} wird heruntergeladen, etwa {size}.",
    again: "Noch einmal herunterladen",
    retry: "Erneut versuchen",
  },
});

const FORMATS = [
  { value: "homejam", label: "Homejam" },
  { value: "m3u", label: "M3U" },
  { value: "csv", label: "CSV" },
  { value: "xspf", label: "XSPF" },
  { value: "jspf", label: "JSPF" },
  { value: "rekordbox", label: "rekordbox" },
  { value: "itunes", label: "iTunes" },
  { value: "listenbrainz", label: "ListenBrainz" },
  { value: "lastfm", label: "Last.fm" },
  { value: "scrobbler", label: "Scrobbler" },
] as const;
type ExportFormat = (typeof FORMATS)[number]["value"];

/** Browsers save the answer as a file, however large it is; the page stays. */
function download({ url, file_name }: ExchangeExport): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = file_name;
  document.body.append(link);
  link.click();
  link.remove();
}

export function ExportCard({ playlistId }: { playlistId: number | null }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const [format, setFormat] = useState<ExportFormat>(playlistId === null ? "homejam" : "m3u");
  /** null: all of them. */
  const [chosen, setChosen] = useState<Set<number> | null>(playlistId === null ? null : new Set([playlistId]));
  const [likes, setLikes] = useState(playlistId === null);
  const [plays, setPlays] = useState(playlistId === null);
  const [favorites, setFavorites] = useState(playlistId === null);
  const [settings, setSettings] = useState(playlistId === null);
  const [chosenSongs, setSongs] = useState<"lists" | "own" | "all" | null>(playlistId === null ? null : "lists");
  const [audio, setAudio] = useState<"none" | "aac" | "best">("none");
  const [folder, setFolder] = useState("");

  const library = useQuery({
    queryKey: ["playlists", "library"],
    queryFn: () => api.get<Playlist[]>("/api/playlists?scope=library"),
  });
  // One that the user only looks at is in no list of theirs.
  const isMissing =
    playlistId !== null && library.data !== undefined && !library.data.some((item) => item.id === playlistId);
  const looked = useQuery({
    queryKey: ["playlist", playlistId],
    queryFn: () => api.get<Playlist>(`/api/playlists/${playlistId}`),
    enabled: isMissing,
  });
  const playlists = [...(isMissing && looked.data ? [looked.data] : []), ...(library.data ?? [])];
  const isChosen = (id: number) => chosen === null || chosen.has(id);
  const ids = playlists.filter((item) => isChosen(item.id)).map((item) => item.id);

  const isHomejam = format === "homejam";
  // Other formats have no place for songs outside of a list, so there they become one.
  const songs = chosenSongs ?? (isHomejam ? "own" : "lists");
  const isPlays = format === "listenbrainz" || format === "lastfm" || format === "scrobbler";
  const wantsFolder = format === "rekordbox" || format === "itunes";
  const make = useMutation({
    mutationFn: () =>
      api.post<ExchangeExport>(
        "/api/exchange/export",
        isPlays
          ? { format }
          : {
              format,
              playlists: ids,
              likes,
              songs,
              audio,
              likes_name: t("likes"),
              others_name: t("others"),
              ...(isHomejam ? { plays, favorites, settings } : {}),
              ...(wantsFolder ? { folder } : {}),
            },
      ),
    onSuccess: download,
  });
  // Without them the file would lack playlists, and nobody would notice.
  const isWaiting = !isPlays && (library.data === undefined || (isMissing && looked.data === undefined));
  const isNothing =
    !isPlays && ids.length === 0 && !likes && songs === "lists" && !(isHomejam && (plays || favorites || settings));

  return (
    <section className="space-y-5">
      <div>
        <h2>{t("title")}</h2>
        <p className="mt-0.5 text-sm text-text-muted">{t("hint")}</p>
      </div>
      <div className="space-y-2">
        <Chips label={t("format")} value={format} onChange={setFormat} options={FORMATS} />
        <p className="text-sm text-text-muted">{t(`${format}Hint`)}</p>
      </div>
      {!isPlays && (
        <>
          <div>
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-semibold">{t("playlists")}</h3>
              {playlists.length > 0 && (
                <Button size="sm" variant="ghost" onClick={() => setChosen(ids.length > 0 ? new Set() : null)}>
                  {ids.length > 0 ? t("none") : t("all")}
                </Button>
              )}
            </div>
            {(library.isPending || (isMissing && looked.isPending)) && <Spinner className="h-5 w-5" />}
            {[library, looked].map(
              (query, index) =>
                query.isError && (
                  <p key={index} role="alert" className="text-sm text-danger">
                    {errorMessage(query.error, locale)}{" "}
                    <button
                      type="button"
                      className="font-medium text-accent hover:underline"
                      onClick={() => void query.refetch()}
                    >
                      {t("retry")}
                    </button>
                  </p>
                ),
            )}
            {library.data !== undefined && playlists.length === 0 && (
              <p className="text-sm text-text-muted">{t("noPlaylists")}</p>
            )}
            <div className="-mx-3 max-h-72 overflow-y-auto">
              {playlists.map((item) => (
                <Tick
                  key={item.id}
                  label={item.name}
                  hint={item.track_count === 1 ? t("oneSong") : t("songs", { count: item.track_count })}
                  checked={isChosen(item.id)}
                  onChange={(checked) => {
                    const next = new Set(ids);
                    if (checked) next.add(item.id);
                    else next.delete(item.id);
                    setChosen(next);
                  }}
                />
              ))}
            </div>
            <div className="-mx-3 mt-2">
              <Tick label={t("likes")} checked={likes} onChange={setLikes} />
              {isHomejam && (
                <>
                  <Tick label={t("plays")} checked={plays} onChange={setPlays} />
                  <Tick label={t("favorites")} checked={favorites} onChange={setFavorites} />
                  <Tick label={t("settings")} checked={settings} onChange={setSettings} />
                </>
              )}
            </div>
          </div>
          <div className="space-y-2">
            <h3 className="font-semibold">{t("more")}</h3>
            <Chips
              label={t("more")}
              value={songs}
              onChange={setSongs}
              options={[
                { value: "lists", label: t("lists") },
                { value: "own", label: t("own") },
                { value: "all", label: t("library") },
              ]}
            />
          </div>
          <div className="space-y-2">
            <h3 className="font-semibold">{t("audio")}</h3>
            <Chips
              label={t("audio")}
              value={audio}
              onChange={setAudio}
              options={[
                { value: "none", label: t("without") },
                { value: "aac", label: t("aac") },
                { value: "best", label: t("best") },
              ]}
            />
            <p className="text-sm text-text-muted">
              {audio !== "none" ? t("audioHint") : isHomejam ? t("withoutHint") : t("withoutHintOther")}
            </p>
          </div>
          {wantsFolder && (
            <label className="block max-w-xl text-sm font-medium">
              {t("folder")}
              <input
                className="field mt-1.5"
                value={folder}
                maxLength={500}
                placeholder="C:\Users\…\Music\Homejam"
                onChange={(event) => setFolder(event.target.value)}
              />
              <span className="mt-1 block font-normal text-text-muted">{t("folderHint")}</span>
            </label>
          )}
        </>
      )}
      <Button variant="primary" disabled={make.isPending || isWaiting || isNothing} onClick={() => make.mutate()}>
        <FileDown size={18} aria-hidden="true" />
        {t("export")}
      </Button>
      {make.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(make.error, locale)}
        </p>
      )}
      {make.data !== undefined && !make.isPending && (
        <p role="status" className="text-sm wrap-anywhere">
          {t("started", { name: make.data.file_name, size: formatBytes(make.data.bytes, locale) })}{" "}
          <button type="button" className="font-medium text-accent hover:underline" onClick={() => make.mutate()}>
            {t("again")}
          </button>
        </p>
      )}
    </section>
  );
}
