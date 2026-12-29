import { defineMessages } from "../../i18n";

/** What is wrong with a node, for its card and for the notice on the home page. */
export const problemMessages = defineMessages({
  en: {
    offline: "Not reachable.",
    damaged: "The last check found damaged data. Check the disk of the node.",
    storage_gone: "The folder for the backups is gone. Is the disk connected?",
    storage_full: "There is almost no space left for backups.",
    backup_failed: "The last backup failed.",
    paused_long: "Its backups have been paused for more than a week.",
    files_missing: "The last backup lacks files that the server could not read. The history names them.",
    backup_old: "There has been no complete backup for more than three days.",
    loads_nothing: "It could not load the last songs, although the server could. Its yt-dlp is probably too old, or YouTube blocks only this node: renew it.",
    slow_connection: "The connection is much slower than usual.",
    slow_disk: "The disk is much slower than usual.",
  },
  de: {
    offline: "Nicht erreichbar.",
    damaged: "Die letzte Prüfung hat beschädigte Daten gefunden. Prüfe die Festplatte der Node.",
    storage_gone: "Der Ordner für die Backups ist weg. Ist die Platte angeschlossen?",
    storage_full: "Für Backups ist fast kein Platz mehr.",
    backup_failed: "Das letzte Backup ist fehlgeschlagen.",
    paused_long: "Ihre Backups sind seit über einer Woche pausiert.",
    files_missing: "Im letzten Backup fehlen Dateien, die der Server nicht lesen konnte. Der Verlauf nennt sie.",
    backup_old: "Seit über drei Tagen gab es kein vollständiges Backup.",
    loads_nothing: "Sie konnte die letzten Songs nicht laden, der Server aber schon. Wahrscheinlich ist ihr yt-dlp zu alt, oder YouTube sperrt nur diese Node: Aktualisiere sie.",
    slow_connection: "Die Verbindung ist viel langsamer als sonst.",
    slow_disk: "Die Festplatte ist viel langsamer als sonst.",
  },
});

export const backupMessages = defineMessages({
  en: {
    snapshot: "Copying the database",
    connect: "Opening the backup",
    repair: "Finding what is there already",
    upload: "Uploading",
    uploadRest: "Sending the rest",
    expire: "Sorting out old backups",
    prune: "Making space",
    check: "Reading samples back",
    done: "Complete",
    failed: "Failed",
    paused: "Paused",
    cancelled: "Cancelled",
    interrupted: "Interrupted, goes on by itself",
    running: "Running",
    unreadable: "Some files could not be read.",
    node_failed: "The node stopped answering.",
    error_storage_full: "The node has no space left.",
    backup_gone: "The folder on the node is empty, although there were backups. Is the disk connected?",
    other_key: "The folder on the node holds the backups of another server.",
    error_damaged: "The check found damaged data.",
    untrusted: "The node sent something no honest node has. Do not use it any more, and ask who runs it.",
    restic_failed: "restic reported an error.",
    check_failed: "The backup is complete, but the weekly check could not be made.",
    internal: "Something unexpected went wrong. The log of the server says more.",
  },
  de: {
    snapshot: "Datenbank wird kopiert",
    connect: "Backup wird geöffnet",
    repair: "Schon Hochgeladenes wird gesucht",
    upload: "Wird hochgeladen",
    uploadRest: "Der Rest wird übertragen",
    expire: "Alte Backups werden aussortiert",
    prune: "Platz wird frei gemacht",
    check: "Stichproben werden zurückgelesen",
    done: "Vollständig",
    failed: "Fehlgeschlagen",
    paused: "Pausiert",
    cancelled: "Abgebrochen",
    interrupted: "Unterbrochen, geht von selbst weiter",
    running: "Läuft",
    unreadable: "Manche Dateien ließen sich nicht lesen.",
    node_failed: "Die Node antwortet nicht mehr.",
    error_storage_full: "Die Node hat keinen Platz mehr.",
    backup_gone: "Der Ordner auf der Node ist leer, obwohl es Backups gab. Ist die Platte angeschlossen?",
    other_key: "Im Ordner der Node liegen die Backups eines anderen Servers.",
    error_damaged: "Die Prüfung hat beschädigte Daten gefunden.",
    untrusted: "Die Node hat etwas geschickt, das keine ehrliche Node hat. Benutze sie nicht mehr und frag nach, wer sie betreibt.",
    restic_failed: "restic hat einen Fehler gemeldet.",
    check_failed: "Das Backup ist vollständig, aber die wöchentliche Prüfung ließ sich nicht machen.",
    internal: "Etwas Unerwartetes ist schiefgegangen. Mehr steht im Log des Servers.",
  },
});

type BackupMessage = keyof (typeof backupMessages)["en"];

/** The text for the error of a run. */
export function errorKey(code: string | null): BackupMessage {
  if (code === "storage_full" || code === "damaged") return `error_${code}`;
  return code !== null && code in backupMessages.en ? (code as BackupMessage) : "internal";
}
