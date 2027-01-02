/** Admin area → library of another server: take it over, or send this one. */
import { useEffect, useId, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatBytes } from "../lib/format";
import type {
  IncomingTransfer,
  OutgoingTransfer,
  TransferChoices,
  TransferPreview,
  TransferResult,
  Transfers,
} from "../lib/types";
import { Button } from "../ui/Button";
import { CopyField } from "../ui/CopyField";
import { ConfirmDialog } from "../ui/Dialog";
import { GroupHead } from "../ui/Setting";
import { Spinner } from "../ui/Spinner";

const messages = defineMessages({
  en: {
    heading: "Library of another server",
    intro: "Merges two Homejam servers: accounts, songs, playlists, liked songs and history. What is here stays, and what both have does not appear twice. The other server is not changed.",
    receive: "Take over a library",
    code: "Code for the other server",
    codeHint: "On the other server, open Settings → Admin → Music → Library of another server and paste the code there. It works once, for 24 hours, and is not shown again.",
    waiting: "Waiting for the other server …",
    codeHidden: "The code is not shown again. If you did not paste it yet, create a new one.",
    expired: "The code has expired.",
    newCode: "New code",
    sendLabel: "Code of the receiving server",
    send: "Send this library",
    from: "From {url}",
    to: "To {url}",
    accounts: "Accounts",
    accountsHint: "Whose music is whose? Private songs and playlists go to the account you choose.",
    accountSummary: "{songs} songs, {playlists} playlists, {likes} liked, {plays} plays",
    becomes: "{name} becomes",
    newAccount: "New account “{name}”",
    newAccountHint: "New accounts keep their password and are no admins.",
    skip: "Leave out",
    songs: "Songs",
    songsNew: "New",
    songsPrivate: "{count} of them private",
    songsSame: "Already here",
    songsOther: "Here with another source",
    songsReplaced: "{count} get better audio",
    songsWithout: "Without audio there, stay behind",
    songsLeftOut: "Private songs of left out accounts",
    playlists: "Playlists",
    playlistsNew: "New playlists",
    playlistsMerged: "Join one that is here",
    playlistsLeftOut: "Playlists of left out accounts",
    sameSong: "Songs that are here with another source",
    better: "Take over lossless audio",
    here: "Keep the audio from here",
    both: "Have both versions",
    samePlaylist: "Playlists with the same name",
    merge: "Merge them",
    separate: "Keep them apart",
    examples: "Show these songs",
    exampleKept: "stays as it is",
    exampleReplaced: "{here} becomes {there}",
    unknownQuality: "unknown",
    copy: "{size} in {files} files will be copied. {free} are free.",
    copyNothing: "All files are here already.",
    noSpace: "That does not fit on this server.",
    start: "Merge now",
    cancel: "Cancel",
    cancelTitle: "Cancel the transfer",
    cancelMessage: "What was copied so far is deleted. The library stays as it is.",
    copying: "Copying files",
    copyingHint: "You can close this page. After an interruption it goes on by itself, and the library changes only at the end.",
    progress: "{done} of {total}",
    merging: "Merging the libraries …",
    failed: "The transfer failed. Nothing was changed.",
    retry: "Try again",
    done: "Finished",
    resultSongs: "{count} new songs",
    resultReplaced: "{count} songs with better audio",
    resultPlaylists: "{count} new playlists",
    resultPlaylistSongs: "{count} songs added to your playlists",
    resultLikes: "{count} liked songs",
    resultPlays: "{count} plays in the history",
    resultAccounts: "New accounts: {names}",
    resultWithout: "{count} songs without audio stayed behind",
    resultNothing: "There was nothing new.",
    doneHint: "You can repeat this at any time: only what is new is copied then. Speakers, analyzers, iPhone shortcuts and cookies.txt have to be set up here again.",
    close: "Close",
    connecting: "Connecting …",
    preparing: "Sending the list of songs …",
    review: "Continue on the other server: it shows what is about to happen.",
    offline: "The other server does not answer. This one keeps trying.",
    sent: "The library has arrived.",
  },
  de: {
    heading: "Bibliothek eines anderen Servers",
    intro: "Führt zwei Homejam-Server zusammen: Konten, Songs, Playlists, Lieblingssongs und Verlauf. Was hier ist, bleibt, und was beide haben, gibt es danach nicht doppelt. Der andere Server wird nicht verändert.",
    receive: "Bibliothek übernehmen",
    code: "Code für den anderen Server",
    codeHint: "Öffne auf dem anderen Server Einstellungen → Verwaltung → Musik → Bibliothek eines anderen Servers und füge den Code dort ein. Er gilt einmal, 24 Stunden lang, und wird nicht noch einmal angezeigt.",
    waiting: "Warte auf den anderen Server …",
    codeHidden: "Der Code wird nicht noch einmal angezeigt. Falls du ihn noch nicht eingefügt hast, erstelle einen neuen.",
    expired: "Der Code ist abgelaufen.",
    newCode: "Neuer Code",
    sendLabel: "Code des empfangenden Servers",
    send: "Diese Bibliothek senden",
    from: "Von {url}",
    to: "An {url}",
    accounts: "Konten",
    accountsHint: "Wem gehört was? Private Songs und Playlists gehen an das Konto, das du auswählst.",
    accountSummary: "{songs} Songs, {playlists} Playlists, {likes} Lieblingssongs, {plays} Mal gehört",
    becomes: "{name} wird zu",
    newAccount: "Neues Konto „{name}“",
    newAccountHint: "Neue Konten behalten ihr Passwort und sind keine Admins.",
    skip: "Weglassen",
    songs: "Songs",
    songsNew: "Neu",
    songsPrivate: "davon {count} privat",
    songsSame: "Schon hier",
    songsOther: "Hier aus einer anderen Quelle",
    songsReplaced: "{count} bekommen besseren Ton",
    songsWithout: "Dort ohne Audio, bleiben zurück",
    songsLeftOut: "Private Songs weggelassener Konten",
    playlists: "Playlists",
    playlistsNew: "Neue Playlists",
    playlistsMerged: "Kommen in eine vorhandene",
    playlistsLeftOut: "Playlists weggelassener Konten",
    sameSong: "Songs, die hier eine andere Quelle haben",
    better: "Verlustfreies Audio übernehmen",
    here: "Audio von hier behalten",
    both: "Beide Versionen haben",
    samePlaylist: "Playlists mit gleichem Namen",
    merge: "Zusammenführen",
    separate: "Getrennt lassen",
    examples: "Diese Songs anzeigen",
    exampleKept: "bleibt, wie er ist",
    exampleReplaced: "aus {here} wird {there}",
    unknownQuality: "unbekannt",
    copy: "{size} in {files} Dateien werden kopiert. {free} sind frei.",
    copyNothing: "Alle Dateien sind schon hier.",
    noSpace: "Das passt nicht auf diesen Server.",
    start: "Jetzt zusammenführen",
    cancel: "Abbrechen",
    cancelTitle: "Übertragung abbrechen",
    cancelMessage: "Was bisher kopiert wurde, wird gelöscht. Die Bibliothek bleibt, wie sie ist.",
    copying: "Dateien werden kopiert",
    copyingHint: "Du kannst diese Seite schließen. Nach einer Unterbrechung geht es von selbst weiter, und die Bibliothek ändert sich erst ganz am Ende.",
    progress: "{done} von {total}",
    merging: "Bibliotheken werden zusammengeführt …",
    failed: "Die Übertragung ist fehlgeschlagen. Es wurde nichts verändert.",
    retry: "Noch einmal versuchen",
    done: "Fertig",
    resultSongs: "{count} neue Songs",
    resultReplaced: "{count} Songs mit besserem Ton",
    resultPlaylists: "{count} neue Playlists",
    resultPlaylistSongs: "{count} Songs in vorhandenen Playlists ergänzt",
    resultLikes: "{count} Lieblingssongs",
    resultPlays: "{count} Einträge im Verlauf",
    resultAccounts: "Neue Konten: {names}",
    resultWithout: "{count} Songs ohne Audio sind zurückgeblieben",
    resultNothing: "Es gab nichts Neues.",
    doneHint: "Du kannst das jederzeit wiederholen: Dann wird nur kopiert, was neu ist. Lautsprecher, Analyzer, iPhone-Kurzbefehle und cookies.txt müssen hier neu eingerichtet werden.",
    close: "Schließen",
    connecting: "Verbinde …",
    preparing: "Die Liste der Songs wird gesendet …",
    review: "Weiter geht es auf dem anderen Server: Er zeigt, was passieren wird.",
    offline: "Der andere Server antwortet nicht. Dieser versucht es weiter.",
    sent: "Die Bibliothek ist angekommen.",
  },
});

const QUERY_KEY = ["admin", "transfer"];
const PATH = "/api/admin/transfer";
/** The steps are not sent as events: only this page shows them. */
const REFRESH_MS = 2000;

function isMoving({ incoming, outgoing }: Transfers): boolean {
  const receives = incoming !== null && !incoming.expired && ["waiting", "copying", "merging"].includes(incoming.status);
  return receives || (outgoing !== null && !["done", "failed"].includes(outgoing.status));
}

export function TransferSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [code, setCode] = useState<string | null>(null);
  const codeField = useId();
  const refresh = () => queryClient.invalidateQueries({ queryKey: QUERY_KEY });

  const state = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => api.get<Transfers>(PATH),
    refetchInterval: (query) => (query.state.data && isMoving(query.state.data) ? REFRESH_MS : false),
  });
  const create = useMutation({
    mutationFn: () => api.post<{ code: string }>(`${PATH}/incoming`),
    onSuccess: (answer) => {
      setCode(answer.code);
      return refresh();
    },
  });
  const send = useMutation({
    mutationFn: (value: string) => api.post<Transfers>(`${PATH}/outgoing`, { code: value }),
    onSuccess: (answer) => queryClient.setQueryData(QUERY_KEY, answer),
  });

  const isDone = state.data?.incoming?.status === "done";
  useEffect(() => {
    // New accounts, more songs and more storage: all of the admin area.
    if (isDone) {
      void queryClient.invalidateQueries({
        queryKey: ["admin"],
        predicate: (query) => query.queryKey[1] !== "transfer",
      });
    }
  }, [isDone, queryClient]);

  const failed = [create, send].find((request) => request.isError);
  const incoming = state.data?.incoming ?? null;
  const outgoing = state.data?.outgoing ?? null;

  return (
    <section className="space-y-3">
      <GroupHead title={t("heading")} hint={t("intro")} />
      {(failed !== undefined || state.isError) && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(failed?.error ?? state.error, locale)}
        </p>
      )}
      {state.isPending && <Spinner />}
      {incoming !== null && (
        <Incoming transfer={incoming} code={code} onNewCode={() => create.mutate()} />
      )}
      {outgoing !== null && <Outgoing transfer={outgoing} />}
      {state.data && incoming === null && outgoing === null && (
        <div className="card rows">
          <div>
            <Button disabled={create.isPending} onClick={() => create.mutate()}>
              <Download size={14} aria-hidden="true" />
              {t("receive")}
            </Button>
          </div>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              const value = new FormData(event.currentTarget).get("code");
              if (typeof value === "string" && value.trim()) send.mutate(value.trim());
            }}
          >
            <div className="min-w-0 flex-1 basis-60">
              <label htmlFor={codeField} className="block text-sm font-medium">
                {t("sendLabel")}
              </label>
              <input
                id={codeField}
                name="code"
                className="field mt-1.5"
                autoComplete="off"
                spellCheck={false}
                maxLength={500}
                placeholder="https://…/#bt_…"
                required
              />
            </div>
            <Button type="submit" variant="secondary" disabled={send.isPending}>
              <Upload size={14} aria-hidden="true" />
              {t("send")}
            </Button>
          </form>
        </div>
      )}
    </section>
  );
}

// --- receiving --------------------------------------------------------------------------------------------

interface IncomingProps {
  transfer: IncomingTransfer;
  code: string | null;
  onNewCode: () => void;
}

function Incoming({ transfer, code, onNewCode }: IncomingProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const update = (answer: Transfers) => queryClient.setQueryData(QUERY_KEY, answer);
  const choose = useMutation({
    mutationFn: (choices: TransferChoices) => api.put<Transfers>(`${PATH}/incoming/choices`, { ...choices }),
    onSuccess: update,
  });
  const start = useMutation({
    mutationFn: () => api.post<Transfers>(`${PATH}/incoming/start`),
    onSuccess: update,
  });
  const failed = [choose, start].find((request) => request.isError);
  const { status, preview } = transfer;

  return (
    <div className="card space-y-5">
      {transfer.source_url !== null && (
        <p className="truncate text-sm text-text-muted">{t("from", { url: transfer.source_url })}</p>
      )}
      {status === "waiting" && (
        <>
          {transfer.expired ? (
            <p className="text-sm">{t("expired")}</p>
          ) : (
            <>
              {code !== null && <CopyField id="transfer-code" label={t("code")} value={code} />}
              <p className="text-sm text-text-muted">{t(code !== null ? "codeHint" : "codeHidden")}</p>
              <p className="text-sm" role="status">
                {t("waiting")}
              </p>
              {transfer.error_code !== null && (
                <p className="text-sm text-danger" role="alert">
                  {errorMessage(transfer.error_code, locale)}
                </p>
              )}
            </>
          )}
        </>
      )}
      {status === "review" && preview !== null && (
        <Review
          transfer={transfer}
          preview={preview}
          disabled={choose.isPending || start.isPending}
          onChoose={(changes) => choose.mutate({ ...transfer.choices, ...changes })}
        />
      )}
      {(status === "copying" || status === "merging") && <Progress transfer={transfer} />}
      {status === "failed" && (
        <div className="space-y-1 text-sm" role="alert">
          <p>{t("failed")}</p>
          <p className="text-danger">{errorMessage(transfer.error_code ?? "unknown_error", locale)}</p>
        </div>
      )}
      {status === "done" && transfer.result !== null && (
        <Result result={transfer.result}>
          <p className="text-sm text-text-muted">{t("doneHint")}</p>
        </Result>
      )}
      {failed !== undefined && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(failed.error, locale)}
        </p>
      )}
      <Actions direction="incoming" status={status}>
        {status === "waiting" && (transfer.expired || code === null) && (
          <Button variant="secondary" onClick={onNewCode}>
            {t("newCode")}
          </Button>
        )}
        {status === "review" && preview !== null && (
          <Button
            variant="primary"
            disabled={choose.isPending || start.isPending || preview.copy_bytes > transfer.free_bytes}
            onClick={() => start.mutate()}
          >
            {t("start")}
          </Button>
        )}
        {status === "failed" && (
          <Button variant="primary" disabled={start.isPending} onClick={() => start.mutate()}>
            {t("retry")}
          </Button>
        )}
      </Actions>
    </div>
  );
}

interface ReviewProps {
  transfer: IncomingTransfer;
  preview: TransferPreview;
  disabled: boolean;
  onChoose: (changes: Partial<TransferChoices>) => void;
}

function Review({ transfer, preview, disabled, onChoose }: ReviewProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const count = (value: number) => value.toLocaleString(locale);
  const { songs, playlists } = preview;
  const { choices } = transfer;
  // With "both" none is left that is counted as another source, but the choice has to stay.
  const hasOtherSources = songs.kept + songs.replaced > 0 || choices.same_song !== "better";
  const hasSameNames = playlists.merged > 0 || choices.same_playlist !== "merge";

  return (
    <>
      <div className="space-y-3">
        <div>
          <h3 className="text-sm font-semibold">{t("accounts")}</h3>
          <p className="mt-0.5 text-sm text-text-muted">{t("accountsHint")}</p>
        </div>
        <ul className="space-y-3">
          {preview.accounts.map((account) => (
            <li key={account.id} className="grid grid-cols-1 items-center gap-x-4 gap-y-1.5 sm:grid-cols-2">
              <div className="min-w-0">
                <div className="truncate text-sm font-medium">{account.username}</div>
                <div className="text-sm text-text-muted">
                  {t("accountSummary", {
                    songs: count(account.songs),
                    playlists: count(account.playlists),
                    likes: count(account.likes),
                    plays: count(account.plays),
                  })}
                </div>
              </div>
              <select
                className="field"
                aria-label={t("becomes", { name: account.username })}
                value={account.choice}
                disabled={disabled}
                onChange={(event) => {
                  const value = event.target.value;
                  const choice = value === "new" || value === "skip" ? value : Number(value);
                  onChoose({ users: { ...choices.users, [account.id]: choice } });
                }}
              >
                {transfer.users.map((user) => (
                  <option key={user.id} value={user.id}>
                    {user.username}
                  </option>
                ))}
                <option value="new">{t("newAccount", { name: account.new_name ?? account.username })}</option>
                <option value="skip">{t("skip")}</option>
              </select>
            </li>
          ))}
        </ul>
        {preview.accounts.some((account) => account.choice === "new") && (
          <p className="text-sm text-text-muted">{t("newAccountHint")}</p>
        )}
      </div>

      <Counts
        title={t("songs")}
        rows={[
          [t("songsNew"), songs.new, songs.new_private > 0 && t("songsPrivate", { count: count(songs.new_private) })],
          [t("songsSame"), songs.same],
          [
            t("songsOther"),
            songs.kept + songs.replaced,
            songs.replaced > 0 && t("songsReplaced", { count: count(songs.replaced) }),
          ],
          [t("songsWithout"), songs.without_audio],
          [t("songsLeftOut"), songs.left_out],
        ]}
      />
      {hasOtherSources && (
        <div className="space-y-2">
          <Choice
            label={t("sameSong")}
            value={choices.same_song}
            options={{ better: t("better"), here: t("here"), both: t("both") }}
            disabled={disabled}
            onChange={(value) => onChoose({ same_song: value })}
          />
          {preview.examples.length > 0 && <Examples songs={preview.examples} />}
        </div>
      )}

      <Counts
        title={t("playlists")}
        rows={[
          [t("playlistsNew"), playlists.new],
          [t("playlistsMerged"), playlists.merged],
          [t("playlistsLeftOut"), playlists.left_out],
        ]}
      />
      {hasSameNames && (
        <Choice
          label={t("samePlaylist")}
          value={choices.same_playlist}
          options={{ merge: t("merge"), both: t("separate") }}
          disabled={disabled}
          onChange={(value) => onChoose({ same_playlist: value })}
        />
      )}

      <div className="space-y-1 text-sm">
        <p>
          {preview.copy_files === 0
            ? t("copyNothing")
            : t("copy", {
                size: formatBytes(preview.copy_bytes),
                files: count(preview.copy_files),
                free: formatBytes(transfer.free_bytes),
              })}
        </p>
        {preview.copy_bytes > transfer.free_bytes && (
          <p className="text-danger" role="alert">
            {t("noSpace")}
          </p>
        )}
      </div>
    </>
  );
}

/** Rows with nothing to say are left out, except the first one. */
function Counts({ title, rows }: { title: string; rows: Array<[string, number, (string | false)?]> }) {
  const locale = useLocale((state) => state.locale);
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <dl className="mt-1.5 space-y-1.5 text-sm">
        {rows
          .filter(([, value], index) => index === 0 || value > 0)
          .map(([label, value, note]) => (
            <div key={label} className="flex justify-between gap-4">
              <dt className="text-text-muted">{label}</dt>
              <dd className="text-right font-medium tabular-nums">
                {value.toLocaleString(locale)}
                {note && <span className="block font-normal text-text-muted">{note}</span>}
              </dd>
            </div>
          ))}
      </dl>
    </div>
  );
}

interface ChoiceProps<Value extends string> {
  label: string;
  value: Value;
  options: Record<Value, string>;
  disabled: boolean;
  onChange: (value: Value) => void;
}

function Choice<Value extends string>({ label, value, options, disabled, onChange }: ChoiceProps<Value>) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <select
        id={id}
        className="field mt-1.5"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value as Value)}
      >
        {(Object.keys(options) as Value[]).map((key) => (
          <option key={key} value={key}>
            {options[key]}
          </option>
        ))}
      </select>
    </div>
  );
}

function Examples({ songs }: { songs: TransferPreview["examples"] }) {
  const t = useT(messages);
  const quality = (value: string | null) => value ?? t("unknownQuality");
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-text-muted">{t("examples")}</summary>
      <ul className="mt-2 max-h-72 space-y-1.5 overflow-y-auto">
        {songs.map((song, index) => (
          <li key={index} className="flex justify-between gap-4">
            <span className="min-w-0 truncate">
              {song.title} <span className="text-text-muted">{song.artist}</span>
            </span>
            <span className="shrink-0 text-text-muted">
              {song.replaced
                ? t("exampleReplaced", { here: quality(song.here), there: quality(song.there) })
                : t("exampleKept")}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

// --- sending ------------------------------------------------------------------------------------------------

function Outgoing({ transfer }: { transfer: OutgoingTransfer }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const retry = useMutation({
    mutationFn: () => api.post<Transfers>(`${PATH}/outgoing/retry`),
    onSuccess: (answer) => queryClient.setQueryData(QUERY_KEY, answer),
  });
  const { status } = transfer;
  return (
    <div className="card space-y-5">
      <p className="truncate text-sm text-text-muted">{t("to", { url: transfer.url })}</p>
      {(status === "connecting" || status === "preparing" || status === "review") && (
        <p className="text-sm" role="status">
          {t(status)}
        </p>
      )}
      {(status === "copying" || status === "merging") && <Progress transfer={transfer} />}
      {status === "done" && transfer.result !== null && (
        <Result result={transfer.result}>
          <p className="text-sm text-text-muted">{t("sent")}</p>
        </Result>
      )}
      {transfer.offline && status !== "failed" && <p className="text-sm text-text-muted">{t("offline")}</p>}
      {transfer.error_code !== null && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(transfer.error_code, locale)}
        </p>
      )}
      {retry.isError && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(retry.error, locale)}
        </p>
      )}
      <Actions direction="outgoing" status={status}>
        {transfer.can_retry && (
          <Button variant="primary" disabled={retry.isPending} onClick={() => retry.mutate()}>
            {t("retry")}
          </Button>
        )}
      </Actions>
    </div>
  );
}

// --- both -----------------------------------------------------------------------------------------------------

function Progress({ transfer }: { transfer: IncomingTransfer | OutgoingTransfer }) {
  const t = useT(messages);
  const percent = transfer.total_bytes > 0 ? (transfer.done_bytes / transfer.total_bytes) * 100 : 0;
  if (transfer.status === "merging") {
    return (
      <p className="text-sm" role="status">
        {t("merging")}
      </p>
    );
  }
  return (
    <div>
      <div className="flex flex-wrap justify-between gap-x-4 text-sm">
        <span>{t("copying")}</span>
        <span className="font-medium tabular-nums">
          {t("progress", { done: formatBytes(transfer.done_bytes), total: formatBytes(transfer.total_bytes) })}
        </span>
      </div>
      <div
        className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-surface-hover"
        role="progressbar"
        aria-label={t("copying")}
        aria-valuenow={Math.floor(percent)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, percent)}%` }} />
      </div>
      <p className="mt-1.5 text-sm text-text-muted">{t("copyingHint")}</p>
    </div>
  );
}

function Result({ result, children }: { result: TransferResult; children: ReactNode }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const rows = (
    [
      ["resultSongs", result.songs],
      ["resultReplaced", result.replaced],
      ["resultPlaylists", result.playlists],
      ["resultPlaylistSongs", result.playlist_songs],
      ["resultLikes", result.likes],
      ["resultPlays", result.plays],
    ] as const
  ).filter(([, value]) => value > 0);
  return (
    <div className="space-y-2" role="status">
      <h3 className="text-sm font-semibold">{t("done")}</h3>
      <ul className="space-y-1 text-sm">
        {rows.map(([key, value]) => (
          <li key={key}>{t(key, { count: value.toLocaleString(locale) })}</li>
        ))}
        {result.accounts.length > 0 && <li>{t("resultAccounts", { names: result.accounts.join(", ") })}</li>}
        {rows.length === 0 && result.accounts.length === 0 && <li>{t("resultNothing")}</li>}
        {result.without_audio > 0 && (
          <li className="text-text-muted">
            {t("resultWithout", { count: result.without_audio.toLocaleString(locale) })}
          </li>
        )}
      </ul>
      {children}
    </div>
  );
}

interface ActionsProps {
  direction: "incoming" | "outgoing";
  status: IncomingTransfer["status"] | OutgoingTransfer["status"];
  children?: ReactNode;
}

/** Cancel or close, next to what else can be done. Only the merge itself cannot be stopped. */
function Actions({ direction, status, children }: ActionsProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [asks, setAsks] = useState(false);
  const discard = useMutation({
    mutationFn: () => api.delete<void>(`${PATH}/${direction}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUERY_KEY }),
  });
  const isOver = status === "done" || (status === "failed" && direction === "outgoing");
  const losesFiles = direction === "incoming" && (status === "copying" || status === "failed");
  return (
    <>
      {discard.isError && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(discard.error, locale)}
        </p>
      )}
      {(status !== "merging" || direction === "outgoing") && (
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            variant="ghost"
            disabled={discard.isPending}
            onClick={() => (losesFiles ? setAsks(true) : discard.mutate())}
          >
            {t(isOver ? "close" : "cancel")}
          </Button>
          {children}
        </div>
      )}
      <ConfirmDialog
        open={asks}
        title={t("cancelTitle")}
        message={t("cancelMessage")}
        confirmLabel={t("cancelTitle")}
        danger
        onConfirm={() => discard.mutate()}
        onClose={() => setAsks(false)}
      />
    </>
  );
}
