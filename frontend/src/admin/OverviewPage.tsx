/** First page of the admin area: what needs somebody, how everything is, and the way to each page. */
import { ChevronRight, CircleCheck, TriangleAlert } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatBytes, formatDateTime, formatRelative } from "../lib/format";
import type { AdminStats, Analyzers } from "../lib/types";
import { adminPath, SECTION_ICONS, type AdminSection } from "../settings/SettingsLayout";
import { Facts, GroupHead } from "../ui/Setting";
import { Spinner } from "../ui/Spinner";
import { problemMessages } from "./nodes/messages";
import { useNodes } from "./nodes/useNodes";
import { useInvites, useMusicFolders, useStats } from "./stats";
import { StorageSection } from "./StorageSection";

const messages = defineMessages({
  en: {
    fine: "Everything is fine",
    fineHint: "Nothing needs you right now.",
    attention: "Needs your attention",
    node: "Node {name}: {problem}",
    key: "The key of the backups is not stored yet. The backups begin after that.",
    keyMissing: "The server has lost the key of the backups.",
    noRestic: "restic is missing on the server, so there are no backups.",
    blocked: "YouTube blocks the line of the server until {when}.",
    diskFull: "The disk of the server is almost full: {free} free.",
    folder: "Music folder {name} cannot be read at the moment.",
    missing: "{count} songs in the music folder {name} have lost their file.",
    users: "Users",
    invites: "{count} open invites",
    invitesOne: "1 open invite",
    invitesNone: "No open invites",
    music: "Songs",
    folders: "{count} music folders",
    foldersOne: "1 music folder",
    foldersNone: "No music folders",
    downloads: "Downloads",
    idle: "None",
    running: "{count} running",
    lastDownload: "Last one {when}",
    neverDownload: "Nothing loaded yet",
    nodes: "Nodes",
    nodesOnline: "{online} of {total} online",
    nodesNone: "None",
    nodesNoneHint: "Keep backups on another computer",
    lastBackup: "Last backup {when}",
    noBackup: "No backup yet",
    analysis: "Sound analysis",
    analysisNone: "Not set up",
    analysisNoneHint: "For the search by sound",
    analyzerOnline: "Analyzer online",
    analyzerOffline: "Analyzer offline",
    server: "Server",
    publicUrl: "Public URL",
    lastCopy: "Last copy of the database",
  },
  de: {
    fine: "Alles in Ordnung",
    fineHint: "Gerade braucht dich nichts.",
    attention: "Braucht dich",
    node: "Node {name}: {problem}",
    key: "Der Schlüssel der Backups ist noch nicht gespeichert. Erst danach beginnen die Backups.",
    keyMissing: "Der Server hat den Schlüssel der Backups verloren.",
    noRestic: "Auf dem Server fehlt restic, darum gibt es keine Backups.",
    blocked: "YouTube sperrt die Leitung des Servers bis {when}.",
    diskFull: "Die Platte des Servers ist fast voll: {free} frei.",
    folder: "Der Musikordner {name} lässt sich gerade nicht lesen.",
    missing: "{count} Songs im Musikordner {name} haben ihre Datei verloren.",
    users: "Nutzer",
    invites: "{count} offene Einladungen",
    invitesOne: "1 offene Einladung",
    invitesNone: "Keine offenen Einladungen",
    music: "Songs",
    folders: "{count} Musikordner",
    foldersOne: "1 Musikordner",
    foldersNone: "Keine Musikordner",
    downloads: "Downloads",
    idle: "Keine",
    running: "{count} laufen",
    lastDownload: "Zuletzt {when}",
    neverDownload: "Noch nichts geladen",
    nodes: "Nodes",
    nodesOnline: "{online} von {total} online",
    nodesNone: "Keine",
    nodesNoneHint: "Backups auf einem anderen Rechner",
    lastBackup: "Letztes Backup {when}",
    noBackup: "Noch kein Backup",
    analysis: "Klanganalyse",
    analysisNone: "Nicht eingerichtet",
    analysisNoneHint: "Für die Suche nach Klang",
    analyzerOnline: "Analyzer online",
    analyzerOffline: "Analyzer offline",
    server: "Server",
    publicUrl: "Öffentliche URL",
    lastCopy: "Letzte Kopie der Datenbank",
  },
});

const GB = 1024 ** 3;

/** The smaller free space when a disk is almost full; a twentieth of a very large one is still plenty. */
function almostFull(storage: AdminStats["storage"]): number | null {
  const disks: Array<[number | null, number | null]> = [
    [storage.disk_free_bytes, storage.disk_total_bytes],
    [storage.media_disk_free_bytes, storage.media_disk_total_bytes],
  ];
  const full = disks.flatMap(([free, total]) =>
    free !== null && total !== null && free < total / 20 && free < 20 * GB ? [free] : [],
  );
  return full.length > 0 ? Math.min(...full) : null;
}

interface Attention {
  text: string;
  to: AdminSection;
}

function useAttention(stats: AdminStats | undefined): Attention[] {
  const t = useT(messages);
  const tProblem = useT(problemMessages);
  const locale = useLocale((state) => state.locale);
  const nodes = useNodes().data;
  const folders = useMusicFolders().data ?? [];
  const found: Attention[] = [];
  for (const node of nodes?.nodes ?? []) {
    const problem = node.problems[0];
    if (problem !== undefined) found.push({ text: t("node", { name: node.name, problem: tProblem(problem) }), to: "nodes" });
  }
  if (nodes && nodes.nodes.length > 0) {
    if (!nodes.available) found.push({ text: t("noRestic"), to: "nodes" });
    else if (nodes.key !== "saved") found.push({ text: t(nodes.key === "missing" ? "keyMissing" : "key"), to: "nodes" });
  }
  if (nodes?.load?.state === "blocked" && nodes.load.until !== null) {
    found.push({ text: t("blocked", { when: formatDateTime(nodes.load.until, locale) }), to: "downloads" });
  }
  const free = stats ? almostFull(stats.storage) : null;
  if (free !== null) found.push({ text: t("diskFull", { free: formatBytes(free, locale) }), to: "overview" });
  for (const folder of folders) {
    if (folder.id === null) continue;
    if (folder.problem !== null) found.push({ text: t("folder", { name: folder.name }), to: "music" });
    else if (folder.missing > 0) {
      found.push({ text: t("missing", { name: folder.name, count: folder.missing.toLocaleString(locale) }), to: "music" });
    }
  }
  return found;
}

export function OverviewPage() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const stats = useStats();
  const data = stats.data;
  const attention = useAttention(data);

  return (
    <>
      {stats.isError && !data && <p className="text-sm text-danger">{errorMessage(stats.error, locale)}</p>}
      {attention.length > 0 ? <AttentionCard items={attention} /> : data && <Fine />}
      <Tiles stats={data} />
      {stats.isPending && <Spinner />}
      {data && (
        <>
          <StorageSection storage={data.storage} tracks={data.tracks} />
          <section className="space-y-3">
            <GroupHead title={t("server")} />
            <div className="card">
              <Facts
                rows={[
                  [t("publicUrl"), data.config.public_url],
                  [t("lastCopy"), data.last_backup_at ? formatDateTime(data.last_backup_at, locale) : "–"],
                ]}
              />
            </div>
          </section>
        </>
      )}
    </>
  );
}

function Fine() {
  const t = useT(messages);
  return (
    <section className="hero flex items-center gap-4 rounded-2xl p-4">
      <CircleCheck size={26} aria-hidden="true" className="shrink-0 text-accent" />
      <div>
        <h2 className="text-base">{t("fine")}</h2>
        <p className="text-sm text-text-muted">{t("fineHint")}</p>
      </div>
    </section>
  );
}

function AttentionCard({ items }: { items: Attention[] }) {
  const t = useT(messages);
  return (
    <section className="space-y-3">
      <h2>{t("attention")}</h2>
      <ul className="card rows">
        {items.map(({ text, to }) => {
          const content = (
            <>
              <TriangleAlert size={18} aria-hidden="true" className="shrink-0 text-danger" />
              <span className="min-w-0 flex-1 wrap-anywhere">{text}</span>
            </>
          );
          return (
            <li key={text}>
              {/* What stands further down on this page needs no link. */}
              {to === "overview" ? (
                <div className="flex items-center gap-3 text-sm">{content}</div>
              ) : (
                <Link to={adminPath(to)} className="group flex items-center gap-3 rounded-lg text-sm pointer-coarse:min-h-8">
                  {content}
                  <ChevronRight size={18} aria-hidden="true" className="shrink-0 text-text-muted group-hover:text-text" />
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** One for each page: on phones they are its only navigation. */
function Tiles({ stats }: { stats: AdminStats | undefined }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const invites = useInvites().data;
  const folders = useMusicFolders().data?.filter((folder) => folder.id !== null).length;
  const nodes = useNodes().data?.nodes;
  const analysis = useQuery({ queryKey: ["analyzers"], queryFn: () => api.get<Analyzers>("/api/analyzers") }).data;
  const count = (value: number) => value.toLocaleString(locale);
  const ago = (iso: string) => formatRelative(iso, locale);

  const sound = analysis?.progress.find((part) => part.kind === "sound");
  const hasAnalyzer = (analysis?.analyzers.length ?? 0) > 0;
  const analyzed = sound && sound.total > 0 ? `${Math.floor((sound.done / sound.total) * 100)} %` : "0 %";
  // ISO dates of the server sort like text.
  const lastBackup = nodes?.flatMap((node) => node.last_backup_at ?? []).sort().at(-1);

  return (
    <ul className="grid grid-cols-2 gap-3 *:last:col-span-2 @4xl:grid-cols-6 @4xl:*:col-span-2 @4xl:*:nth-4:col-span-3 @4xl:*:last:col-span-3">
      <Tile
        section="users"
        title={t("users")}
        value={stats && count(stats.users)}
        hint={
          invites &&
          (invites.length === 0 ? t("invitesNone") : invites.length === 1 ? t("invitesOne") : t("invites", { count: invites.length }))
        }
      />
      <Tile
        section="music"
        title={t("music")}
        value={stats && count(stats.tracks.total)}
        hint={folders === undefined ? undefined : folders === 0 ? t("foldersNone") : folders === 1 ? t("foldersOne") : t("folders", { count: folders })}
      />
      <Tile
        section="downloads"
        title={t("downloads")}
        value={stats && (stats.jobs_active > 0 ? t("running", { count: count(stats.jobs_active) }) : t("idle"))}
        hint={
          stats &&
          (stats.last_download_success_at !== null
            ? t("lastDownload", { when: ago(stats.last_download_success_at) })
            : t("neverDownload"))
        }
      />
      <Tile
        section="nodes"
        title={t("nodes")}
        value={
          nodes &&
          (nodes.length === 0
            ? t("nodesNone")
            : t("nodesOnline", { online: nodes.filter((node) => node.online).length, total: nodes.length }))
        }
        hint={nodes && (nodes.length === 0 ? t("nodesNoneHint") : lastBackup ? t("lastBackup", { when: ago(lastBackup) }) : t("noBackup"))}
      />
      <Tile
        section="analysis"
        title={t("analysis")}
        value={analysis && (hasAnalyzer ? analyzed : t("analysisNone"))}
        hint={
          analysis &&
          (hasAnalyzer
            ? t(analysis.analyzers.some((analyzer) => analyzer.online) ? "analyzerOnline" : "analyzerOffline")
            : t("analysisNoneHint"))
        }
      />
    </ul>
  );
}

interface TileProps {
  section: AdminSection;
  title: string;
  /** Missing while it is loaded: the tile already leads to its page. */
  value: string | undefined;
  hint: string | undefined;
}

function Tile({ section, title, value, hint }: TileProps) {
  const Icon = SECTION_ICONS[section];
  return (
    <li>
      <Link to={adminPath(section)} className="card flex h-full flex-col gap-1 transition-colors hover:bg-surface-hover">
        <span className="flex items-center gap-2 text-sm font-medium text-text-muted">
          <Icon size={18} aria-hidden="true" className="shrink-0 text-accent" />
          <span className="truncate">{title}</span>
        </span>
        <span className="mt-1 text-lg leading-tight font-semibold tabular-nums">{value ?? "…"}</span>
        <span className="text-sm text-text-muted">{hint ?? " "}</span>
      </Link>
    </li>
  );
}
