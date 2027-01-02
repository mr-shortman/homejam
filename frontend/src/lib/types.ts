/** API types. Mirror of the output models of the backend; change both together. Timestamps are ISO 8601 UTC strings. */

export type Role = "admin" | "user";
export type Locale = "en" | "de";
export type Theme = "system" | "dark" | "light";
/** `cover`: the color of the current track; the others are fixed. */
export type AppColor = "cover" | "ocean" | "honey" | "coral" | "fir" | "lilac" | "graphite";
export type TrackStatus = "pending" | "downloading" | "processing" | "ready" | "failed";
export type Visibility = "private" | "shared" | "collaborative";
export type JobStatus = "queued" | "running" | "done" | "failed";
export type JobItemStatus = "queued" | "downloading" | "processing" | "done" | "reused" | "failed" | "skipped";
export type RepeatMode = "off" | "all" | "one";
export type ContextType = "playlist" | "album" | "artist" | "liked" | "tracks" | "search" | "radio" | "explore";

export interface UserRef {
  id: number;
  username: string;
}

export interface User extends UserRef {
  role: Role;
  created_at: string;
}

export interface Me extends User {
  locale: Locale | null;
  theme: Theme;
  color: AppColor;
  normalize_volume: boolean;
  /** Seconds, 0 is off. */
  crossfade_s: number;
  /** Whether the switch "private" of an import is on from the start. */
  import_private: boolean;
  /** Whether analyzers of admins get the private songs as well. */
  analyze_private: boolean;
  /** Whether the radios stand among the playlists. */
  show_radios: boolean;
  /** The smart shuffle adds one song after this many of the list, 1 to 10. */
  smart_shuffle_every: number;
  /** Only the phone apps need it, which can be newer than the server. */
  can_explore?: boolean;
  /** A node can send songs directly, see `player/direct.ts`. */
  direct_songs?: boolean;
}

export interface ArtistRef {
  id: number;
  name: string;
}

export interface AlbumRef {
  id: number;
  title: string;
}

/** OKLCH hue in degrees and how colorful the cover is, from 0 (gray) to 1. */
export interface CoverColor {
  hue: number;
  saturation: number;
}

/** Times in the whole audio, which has the id `source_id`; without an end the rest is played. */
export interface TrackCut {
  source_id: string;
  start_ms: number;
  end_ms: number | null;
}

/** What a cut is asked for with; from 0 without an end is everything. */
export type CutTimes = Pick<TrackCut, "start_ms" | "end_ms">;

/** Measured before conversion. Older tracks only have information on the compatibility stream. */
export interface SourceAudio {
  codec: string;
  bitrate_kbps: number | null;
  sample_rate: number | null;
  bit_depth: number | null;
  channels: number | null;
  size_bytes: number;
  lossless: boolean;
  flac: boolean;
}

export interface AudioDetails {
  source_audio?: SourceAudio | null;
  stream_codec?: string | null;
  stream_bitrate_kbps?: number | null;
  recording_id?: string | null;
}

export interface Recording {
  id: string;
  title: string;
  artist: string;
  album: string | null;
  duration_ms: number | null;
  disambiguation: string | null;
}

export interface ScanStatus {
  private: boolean;
  scanning: boolean;
  last_scan: string | null;
  skipped: number;
}

export interface QualityPageData {
  counts: Record<string, number>;
  tracks: Track[];
  scanner: ScanStatus | null;
}

export interface Track extends AudioDetails {
  isrc?: string | null;
  id: number;
  youtube_id: string;
  soundcloud_url: string | null;
  /** Made from a file of a user; `youtube_id` is then the id of the file. */
  uploaded: boolean;
  /** Missing in tracks that a device stored before there were cuts. */
  cut?: TrackCut | null;
  /** Nobody but the user sees it. */
  private: boolean;
  /** Loaded by the radio; it disappears unless the user keeps it. Missing in tracks that a device stored earlier. */
  temporary?: boolean;
  title: string;
  artist: ArtistRef;
  /** The other artists (`tracks/artists.ts`). Missing in tracks that a device stored before 2026-12-28. */
  guests?: ArtistRef[];
  album: AlbumRef | null;
  year: number | null;
  duration_s: number | null;
  status: TrackStatus;
  error_code: string | null;
  error: string | null;
  /** The picture is `/api/covers/{cover_id}`; read it with `coverId`, stored tracks may lack it. */
  cover_id?: string | null;
  has_cover: boolean;
  cover_color: CoverColor | null;
  gain_db: number | null;
  added_by: UserRef | null;
  added_at: string;
  liked: boolean;
  can_delete: boolean;
  can_make_private: boolean;
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface Artist {
  id: number;
  name: string;
  track_count: number;
  favorite: boolean;
}

/** Two artists that are probably the same, the one with more tracks first. */
export interface ArtistPair {
  artists: [Artist, Artist];
}

export interface ArtistDetail extends Artist {
  albums: Album[];
  /** Albums of other artists with at least one track of this artist. */
  appears_on: Album[];
  tracks: Track[];
  duration_s: number;
}

export interface Album {
  id: number;
  title: string;
  year: number | null;
  artist: ArtistRef;
  track_count: number;
  /** A cover id (`Track.cover_id`); the name is older than those. */
  cover_youtube_id: string | null;
  /** Of this user. */
  favorite: boolean;
}

/** A cover on the server that suits a track: `/api/covers/{cover_id}?original=true`. */
export interface CoverChoice {
  cover_id: string;
  /** From its audio, from another song of the album, or chosen for this track. */
  kind: "original" | "album" | "current";
  title: string;
}

/** A cover on YouTube Music. */
export interface FoundCover {
  url: string;
  kind: "album" | "ep" | "single" | "song";
  title: string;
  artist: string;
  year: number | null;
}

export interface AlbumDetail extends Album {
  tracks: Track[];
  duration_s: number;
}

export interface Playlist {
  id: number;
  name: string;
  description: string;
  visibility: Visibility;
  owner: UserRef;
  track_count: number;
  duration_s: number;
  /** Cover ids, as in `Album`. */
  cover_youtube_ids: string[];
  has_custom_cover: boolean;
  followed: boolean;
  is_owner: boolean;
  can_add: boolean;
  can_reorder: boolean;
  created_at: string;
  updated_at: string;
  /** When this user last heard a song out of it, null: never. Missing in downloads from before 2026-12-25. */
  last_played_at?: string | null;
}

export interface PlaylistEntry {
  track: Track;
  position: number;
  added_by: UserRef | null;
  added_at: string;
  can_remove: boolean;
}

/** A playlist of the library that has a certain track. */
export interface TrackPlaylist {
  playlist_id: number;
  can_remove: boolean;
}

export interface PlaylistDetail extends Playlist {
  entries: PlaylistEntry[];
}

export interface PlaylistMerge {
  playlist: Playlist;
  added: number;
  /** Tracks that were already there or in several of the merged playlists. */
  skipped: number;
}

export interface JobItem {
  id: number;
  position: number;
  youtube_id: string;
  title: string;
  status: JobItemStatus;
  progress: number;
  attempts: number;
  error_code: string | null;
  error: string | null;
  track_id: number | null;
  /** Failed, and the song is still missing. */
  unresolved: boolean;
}

export interface Job {
  id: number;
  url: string;
  type: "video" | "playlist";
  title: string;
  status: JobStatus;
  total: number;
  done: number;
  failed: number;
  skipped: number;
  /** Part of `skipped`: the user stopped them. */
  cancelled: number;
  /** Part of `failed`: the songs that are still missing. */
  unresolved: number;
  playlist_id: number | null;
  created_at: string;
  finished_at: string | null;
  archived_at: string | null;
  private: boolean;
  user: UserRef;
}

export interface JobDetail extends Job {
  items: JobItem[];
}

/** An own music file that waits for its import. */
export interface Upload {
  source_id?: string;
  auto_private?: boolean | null;
  source_audio?: SourceAudio | null;
  recording_id?: string | null;
  id: number;
  file_name: string;
  file_size: number;
  title: string;
  artist: string;
  guests: string[];
  album: string | null;
  year: number | null;
  duration_s: number;
  created_at: string;
  existing_track: ExistingSong | null;
}

/** A new song as the library already has it. */
export interface ExistingSong extends AudioDetails {
  youtube_id?: string;
  id: number;
  title: string;
  artist: string;
  album: string | null;
  duration_s: number | null;
  uploaded: boolean;
  private: boolean;
}

/** An edition of an album that MusicBrainz knows for a CD, with the songs of this disc. */
export interface DiscRelease {
  id: string;
  title: string;
  artist: string;
  date: string | null;
  country: string | null;
  disambiguation: string | null;
  disc: number;
  has_cover: boolean;
  tracks: { title: string; artist: string; artists: string[]; recording_id: string }[];
}

/** An edition that the search by name or barcode found, with a disc of the right length. */
export interface FoundRelease {
  id: string;
  title: string;
  artist: string;
  date: string | null;
  country: string | null;
  disambiguation: string | null;
  format: string | null;
  barcode: string | null;
}

export interface UploadImportResult {
  job: JobDetail | null;
  waiting: number;
}

export interface VideoPreview {
  youtube_id: string;
  title: string;
  artist: string;
  album: string | null;
  year: number | null;
  duration_s: number | null;
  thumbnail_url: string | null;
  source_title: string;
  source_channel: string;
  existing_track_id: number | null;
}

export interface PlaylistPreviewEntry {
  youtube_id: string;
  title: string;
  duration_s: number | null;
  available: boolean;
  existing_track_id: number | null;
}

export interface PlaylistPreview {
  youtube_playlist_id: string;
  title: string;
  channel: string;
  count: number;
  truncated: boolean;
  entries: PlaylistPreviewEntry[];
}

export type Preview =
  | { kind: "needs_choice"; video_id: string; playlist_id: string }
  | { kind: "video"; video: VideoPreview }
  | { kind: "playlist"; playlist: PlaylistPreview };

export interface ImportRequest {
  url: string;
  mode: "video" | "playlist";
  playlist_id?: number;
  title?: string;
  artist?: string;
  /** Without it the default of the user counts. */
  private?: boolean;
  cut?: CutTimes;
}

/** A regular YouTube video in the search. */
export interface YoutubeVideo {
  youtube_id: string;
  title: string;
  channel: string;
  duration_s: number | null;
  thumbnail_url: string | null;
  existing_track_id: number | null;
}

/** A song on SoundCloud in the search. */
export interface SoundcloudTrack {
  url: string;
  title: string;
  channel: string;
  duration_s: number | null;
  thumbnail_url: string | null;
  existing_track_id: number | null;
}

export interface YoutubeMatch {
  kind: "video" | "playlist" | "needs_choice";
  video_id: string | null;
  playlist_id: string | null;
}

export interface SearchResult {
  youtube: YoutubeMatch | null;
  tracks: Track[];
  artists: Artist[];
  albums: Album[];
  playlists: Playlist[];
}

export type YtMusicKind = "album" | "ep" | "single";

export interface YtMusicTrack {
  youtube_id: string | null;
  title: string;
  artists: string[];
  /** Channel ids of `artists`, in the same order; null without a page on YouTube Music. */
  artist_ids: (string | null)[];
  album: string | null;
  duration_s: number | null;
  thumbnail_url: string | null;
  existing_track_id: number | null;
  /** Only in lists of the explore page: the song of the library, which plays without being loaded. */
  track?: Track | null;
}

export interface YtMusicRelease {
  browse_id: string;
  title: string;
  artists: string[];
  /** Channel ids of `artists`, in the same order; null without a page on YouTube Music. */
  artist_ids: (string | null)[];
  kind: YtMusicKind;
  year: number | null;
  thumbnail_url: string | null;
}

export interface YtMusicAlbum extends YtMusicRelease {
  tracks: YtMusicTrack[];
}

export interface YtMusicArtistRef {
  channel_id: string;
  name: string;
  thumbnail_url: string | null;
}

export interface YtMusicArtistRelease extends YtMusicRelease {
  /** What the library has of it; null: nothing, or nothing that the server knows yet. */
  imported: "all" | "some" | null;
}

export interface YtMusicArtist {
  channel_id: string;
  name: string;
  releases: YtMusicArtistRelease[];
  truncated: boolean;
  max_import_releases: number;
}

export interface YtMusicSearchResult {
  songs: YtMusicTrack[];
  albums: YtMusicRelease[];
  artists: YtMusicArtistRef[];
}

export interface HistoryEntry {
  track: Track;
  played_at: string;
}

export interface RadioEntry {
  youtube_id: string;
  title: string;
  artists: string[];
  duration_s: number | null;
  thumbnail_url: string | null;
  state: "waiting" | "loading" | "ready";
  /** Not in the library when it was suggested. */
  new: boolean;
  result: "heard" | "skipped" | null;
  /** As soon as the song can be played. */
  track: Track | null;
}

/** What a radio sounds like compared with the song it began with. */
export type RadioMood = "same" | "sadder" | "happier" | "calmer" | "harder";

/** `GET /api/radios/{seed_track_id}`; `GET /api/radio` is the one that plays, else the last one started, or null. */
export interface Radio {
  /** The track it began with; also the id of the player context. */
  seed_track_id: number;
  title: string;
  artist: string;
  /** The suggestions are still being looked for. */
  starting: boolean;
  /** So are the ones the user asked for with "More songs". */
  extending: boolean;
  /** So are other songs, after the user chose a mood or skipped several. */
  renewing: boolean;
  mood: RadioMood;
  /** The song was analyzed, so that a mood can be chosen. */
  has_moods: boolean;
  /** So many songs, the first one included, are not in the library of the user. */
  unkept: number;
  notice: "youtube_blocked" | "youtube_unavailable" | "no_match" | "no_songs" | null;
  /** The user does not want to see it among the playlists. */
  hidden: boolean;
  /** Always the first song, not one of the entries; null when it was deleted. */
  seed: Track | null;
  /** In the order they play, then those that wait. */
  entries: RadioEntry[];
}

/** `GET /api/radios`: the radios among the playlists, the last one started first. */
export interface RadioRef {
  seed_track_id: number;
  seed: Track;
}

export interface PlayerContext {
  type: ContextType | null;
  id: number | null;
}

/** The copy of the session in localStorage; `volume` is the one of this device. */
export interface PlayerState {
  queue: number[];
  original_queue: number[] | null;
  /** Missing in copies of older versions. */
  queued?: number[];
  index: number;
  position_ms: number;
  context: PlayerContext;
  shuffle: boolean;
  /** Missing in copies of older versions. */
  smart_shuffle?: boolean;
  repeat: RepeatMode;
  volume: number;
}

export type DeviceType = "desktop" | "phone" | "tablet";
export type OutputKind = "local" | "cast" | "sonos" | "dlna" | "snapcast";

export interface Target {
  kind: "client" | "output";
  id: string;
  device_id: string | null;
  name: string;
  type: DeviceType | "player" | "cast" | "sonos" | "dlna" | "snapcast";
  volume: number | null;
}

/** Where the music plays; several speakers can play it together. */
export interface ActiveTarget extends Target {
  /** The one in `id` first. Empty for an app, missing on servers from before 2026-12-28. */
  speakers?: { id: string; name: string }[];
}

export interface Device extends Target {
  online: boolean;
  active: boolean;
  is_group: boolean;
  /** Only for a browser or app that is not reachable; its `id` is the `device_id`. */
  last_seen_at: string | null;
  /** Whether it can be a speaker of a party. */
  party: boolean;
  /** Speakers with the same one can play together; null or missing: only alone. */
  group_key?: string | null;
}

/** Of the error `speaker_in_use`: who hears music on which speaker. */
export interface SpeakerUse {
  name: string;
  user: string;
}

export type PlayerNoticeCode =
  | "target_lost"
  | "taken_over"
  | "play_blocked"
  | "tracks_failed"
  | "transfer_failed";

export interface PlayerSession {
  /** New at every start of the server. */
  epoch: string;
  /** Which of two states of one epoch is newer. */
  seq: number;
  revision: number;
  queue_revision: number;
  index: number;
  track_id: number | null;
  context: PlayerContext;
  shuffle: boolean;
  /** Only together with `shuffle`: the server adds songs that go with the playlist or the liked songs. */
  smart_shuffle: boolean;
  repeat: RepeatMode;
  is_playing: boolean;
  position_ms: number;
  position_revision: number;
  duration_ms: number | null;
  active: ActiveTarget | null;
  /** The device that was asked to take over the music and has not answered yet. */
  pending: Target | null;
  notice: PlayerNoticeCode | null;
  notice_name: string | null;
}

export interface PlayerQueue {
  queue_revision: number;
  queue: number[];
  original_queue: number[] | null;
  /** Positions in `queue` of what the user queued; the other tracks come from the context. */
  queued: number[];
}

export interface PlayerChanges {
  queue?: number[];
  original_queue?: number[] | null;
  /** Only together with `queue`. */
  queued?: number[];
  index?: number;
  context?: PlayerContext;
  shuffle?: boolean;
  smart_shuffle?: boolean;
  repeat?: RepeatMode;
  is_playing?: boolean;
  position_ms?: number;
}

export interface Output {
  id: number;
  bridge: { id: number; name: string };
  kind: OutputKind;
  name: string;
  model: string | null;
  is_group: boolean;
  online: boolean;
  added: boolean;
}

export interface Bridge {
  id: number;
  name: string;
  shared: boolean;
  online: boolean;
  last_seen_at: string | null;
  created_at: string;
}

export interface BridgeCreated extends Bridge {
  token: string;
}

/** A folder on the server whose songs are played where they lie; without an id nobody uses it yet. */
export interface MusicFolder {
  id: number | null;
  name: string;
  /** Null: everybody sees the songs. */
  private_to: { id: number; username: string } | null;
  problem: "not_found" | "overlap" | "empty" | "removed" | null;
  scanning: boolean;
  last_scan_at: string | null;
  songs: number;
  missing: number;
  unreadable: number;
  /** Whether the backups on the nodes contain its files. */
  backup: boolean;
}

/** The AAC files of lossless songs in music folders. */
export interface MusicCopies {
  /** All in advance, not only when a device needs one. */
  ahead: boolean;
  limit_bytes: number;
  all_bytes: number;
}

/** A program on a stronger computer that listens to the songs. */
export interface Analyzer {
  id: number;
  name: string;
  online: boolean;
  last_seen_at: string | null;
  created_at: string;
}

export interface AnalyzerCreated extends Analyzer {
  token: string;
}

export interface Analyzers {
  analyzers: Analyzer[];
  /** `sound` is what a song sounds like, `words` a description of it. */
  progress: Array<{ kind: "sound" | "words"; done: number; failed: number; total: number }>;
}

/** A small program elsewhere that keeps encrypted backups (`nodes.py`). */
export type NodeProblem =
  | "offline"
  | "damaged"
  | "storage_gone"
  | "storage_full"
  | "backup_failed"
  | "paused_long"
  | "backup_old"
  | "files_missing"
  | "loads_nothing"
  | "slow_connection"
  | "slow_disk";

/** How a node, or the server itself, takes part in loading music. */
export interface MusicLoad {
  /** `off`: by an admin. `refused`: whoever runs the node does not want it. */
  state: "off" | "refused" | "ready" | "blocked" | "resting" | "failing";
  /** The end of a block by YouTube. */
  until: string | null;
  /** In the last 24 hours. */
  songs_today: number;
  songs_now: number;
}

export type BackupPhase = "snapshot" | "connect" | "repair" | "upload" | "expire" | "prune" | "check";

export interface NodeSpeeds {
  rtt_ms: number | null;
  /** From the node to the server, and the other way. */
  up_mbit: number | null;
  down_mbit: number | null;
  /** Until the disk answers, and how fast it reads then. */
  disk_ms: number | null;
  disk_mb_s: number | null;
}

export interface NodeSample extends NodeSpeeds {
  at: string;
  free_bytes: number | null;
}

export interface BackupRun {
  id: number;
  status: "running" | "done" | "failed" | "paused" | "cancelled" | "interrupted";
  started_at: string;
  finished_at: string | null;
  steps: Array<{ phase: BackupPhase; started_at: string }>;
  files: number | null;
  total_bytes: number | null;
  /** What was new and had to be sent. */
  added_bytes: number | null;
  unreadable: boolean;
  error_code: string | null;
  error_text: string | null;
}

export interface CurrentBackup {
  run_id: number;
  started_at: string;
  phase: BackupPhase;
  stopping: boolean;
  files_done: number;
  files_total: number;
  bytes_done: number;
  bytes_total: number;
  seconds_left: number | null;
  bytes_per_s: number | null;
  /** What went over the line so far. Files are looked through faster than they can be sent. */
  moved_bytes: number;
}

/** What everybody may know of a node that sends songs. */
export interface SongNode {
  id: number;
  name: string;
  ready: boolean;
}

export interface BackupNode {
  id: number;
  name: string;
  /** Empty: at the same place as the server. */
  place: string;
  online: boolean;
  last_seen_at: string | null;
  created_at: string;
  version: string | null;
  storage: { total_bytes: number; free_bytes: number; used_bytes: number; deleted_bytes: number } | null;
  speeds: NodeSpeeds;
  problems: NodeProblem[];
  paused_at: string | null;
  limit_mbit: number | null;
  queued: boolean;
  current: CurrentBackup | null;
  last_run: BackupRun | null;
  last_backup_at: string | null;
  last_check_at: string | null;
  last_check_ok: boolean | null;
  loads_music: boolean;
  load: MusicLoad;
  /** Whether it gets songs that can be played, and sends them to listeners. */
  keeps_music: boolean;
  delivers: boolean;
  /** Whether the encrypted backup has the songs as well that nodes keep. */
  songs_in_backup: boolean;
  /** It is being emptied before it goes. */
  leaving: boolean;
  music: NodeMusic | null;
}

export interface NodeMusic {
  /** Which songs whoever runs the node takes; null: it stores none. */
  takes: "all" | "own" | null;
  storage: { total_bytes: number; free_bytes: number; used_bytes: number; deleted_bytes: number } | null;
  problem: string | null;
  /** It also has the folder of another server. */
  library: boolean;
  songs: number;
  bytes: number;
  /** What it still gets, or what still has to come back while it is emptied. */
  waiting: number;
  waiting_bytes: number;
  url: string | null;
  reach: "off" | "unknown" | "ok" | "no_answer" | "wrong_answer" | "only_ipv6" | "at_home";
  listeners: number;
}

/** The line of the server and the space for its music. */
export interface Network {
  /** null: nobody has said how fast it is. */
  uplink_mbit: number | null;
  listeners: number;
  reserved_mbit: number;
  /** null: all music stays on the server. */
  music_limit_gb: number | null;
}

export interface BackupNodes {
  nodes: BackupNode[];
  available: boolean;
  /** `new`: not stored by the admin yet. `missing`: stored, but the server has lost it. */
  key: "new" | "saved" | "missing";
  /** In UTC. */
  hour: number;
  next_at: string;
  copies: number;
  /** How many of the copies are away from the server, and in how many places. */
  away: number;
  places: number;
  /** What the server loads itself. */
  load: MusicLoad;
}

/** Taking over the library of another server (`transfer.py`). */
export interface TransferChoices {
  /** Account there -> account here. */
  users: Record<number, number | "new" | "skip">;
  same_song: "better" | "here" | "both";
  same_playlist: "merge" | "both";
}

export interface TransferResult {
  songs: number;
  replaced: number;
  playlists: number;
  playlist_songs: number;
  likes: number;
  plays: number;
  accounts: string[];
  without_audio: number;
}

export interface TransferPreview {
  accounts: Array<{
    id: number;
    username: string;
    choice: number | "new" | "skip";
    new_name: string | null;
    songs: number;
    playlists: number;
    likes: number;
    plays: number;
  }>;
  songs: {
    new: number;
    new_private: number;
    same: number;
    kept: number;
    replaced: number;
    without_audio: number;
    left_out: number;
  };
  playlists: { new: number; merged: number; left_out: number };
  examples: Array<{ title: string; artist: string; replaced: boolean; there: string | null; here: string | null }>;
  copy_files: number;
  copy_bytes: number;
}

interface TransferProgress {
  done_files: number;
  total_files: number;
  done_bytes: number;
  total_bytes: number;
  result: TransferResult | null;
  error_code: string | null;
}

export interface IncomingTransfer extends TransferProgress {
  status: "waiting" | "review" | "copying" | "merging" | "done" | "failed";
  source_url: string | null;
  expired: boolean;
  choices: TransferChoices;
  preview: TransferPreview | null;
  users: UserRef[];
  free_bytes: number;
}

export interface OutgoingTransfer extends TransferProgress {
  status: "connecting" | "preparing" | "review" | "copying" | "merging" | "done" | "failed";
  url: string;
  offline: boolean;
  /** After a failure: the code still works. */
  can_retry: boolean;
}

export interface Transfers {
  incoming: IncomingTransfer | null;
  outgoing: OutgoingTransfer | null;
}

export interface SoundSearchResult {
  /** not_analyzed: no song was analyzed yet; not_ready: the part for search texts is missing; off: switched off. */
  status: "ready" | "not_analyzed" | "not_ready" | "off";
  tracks: Track[];
}

/** What an analyzer found out about a song, and the text a user wrote instead. */
export interface TrackAnalysis {
  analyzed: boolean;
  description: string | null;
  /** `description` was written by a user. */
  edited: boolean;
  /** What the analyzer wrote. */
  original: string | null;
}

export interface SimilarTracks {
  analyzed: boolean;
  items: Track[];
}

export interface SessionInfo {
  id: string;
  user_agent: string | null;
  created_at: string;
  last_seen_at: string;
  current: boolean;
}

export interface ApiToken {
  id: number;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

export interface ApiTokenCreated extends ApiToken {
  token: string;
}

export interface Invite {
  token: string;
  url: string;
  created_by?: UserRef;
  created_at: string;
  expires_at: string;
}

export interface AdminUser extends User {
  track_count: number;
}

/** Something the user heard last, grouped by where it came from. */
export type RecentItem =
  | { type: "playlist"; playlist: Playlist }
  | { type: "album"; album: Album }
  | { type: "radio"; radio: RadioRef }
  | { type: "liked" }
  | { type: "track"; track: Track };

export interface RecentArtist extends ArtistRef {
  /** The cover of the song of the artist that was heard last. */
  cover_id: string | null;
}

/** A release of an artist the user likes. */
export interface NewRelease {
  browse_id: string;
  title: string;
  artists: string[];
  kind: "album" | "ep" | "single";
  year: number | null;
  thumbnail_url: string | null;
  released_at: string;
  /** The album of the library with all of its songs; null when something is missing. */
  album_id: number | null;
}

export interface HomeData {
  recent: RecentItem[];
  recent_artists: RecentArtist[];
  recently_added: Track[];
  new_releases: NewRelease[];
  playlists: Playlist[];
  rediscover: Track[];
  /** What sounds like a song the user heard; empty without an analyzer. */
  similar: { seed: Track; tracks: Track[] }[];
  /** Of the library, but not heard for a month. */
  albums: Album[];
  unheard: Track[];
  /** Good songs to begin a radio with. */
  radio_songs: Track[];
  /** Pictures for the card that leads to the explore page; missing in what the browser kept from an older server. */
  explore_covers?: string[];
}

export interface Explore {
  /** The songs and artists of today are still being looked for. */
  loading: boolean;
  /** The error code of why there are none today. */
  problem: string | null;
  songs: YtMusicTrack[];
  artists: NewArtist[];
  releases: NewRelease[];
  /** The mixes of today, the list of this week and the one of last week. Not from an older server. */
  lists?: ExploreList[];
  /** They are being made; the rest is there already. */
  lists_loading?: boolean;
}

/** A mix of the day (`number` counts from 1), or the new songs of the week that begins at `day`. */
export interface ExploreList {
  id: number;
  kind: "day" | "week";
  day: string;
  number: number;
  /** Some artists it is about. */
  artists: string[];
  /** Pictures of up to four songs. */
  covers: string[];
  song_count: number;
}

/** `GET /api/explore/lists/{id}` */
export interface ExploreListPage extends ExploreList {
  songs: YtMusicTrack[];
}

/** `GET /api/explore/heard`: what the user heard in other apps, from the histories they imported. */
export interface HeardElsewhere {
  songs: number;
  plays: number;
}

export interface NewArtist extends YtMusicArtistRef {
  /** The artist of the user it is similar to. */
  similar_to: string;
  songs: YtMusicTrack[];
}

export interface MoodGroup {
  title: string;
  moods: { id: string; title: string }[];
}

export interface MixRef {
  id: string;
  title: string;
  thumbnail_url: string | null;
}

export interface MoodPage {
  title: string;
  groups: { title: string; mixes: MixRef[] }[];
}

export interface Mix extends MixRef {
  description: string | null;
  songs: YtMusicTrack[];
}

export interface AdminStats {
  tracks: { total: number; ready: number; failed: number; pending: number };
  users: number;
  storage: {
    /** Null until the server has measured its folders for the first time since its start. */
    audio_bytes: number | null;
    covers_bytes: number | null;
    backups_bytes: number | null;
    /** A newer measurement of the folders is on its way. */
    measuring: boolean;
    db_bytes: number;
    disk_free_bytes: number;
    disk_total_bytes: number;
    /** The disk of the audio, null when it is the one of the database. */
    media_disk_free_bytes: number | null;
    media_disk_total_bytes: number | null;
  };
  ytdlp: {
    version: string;
    updates_enabled: boolean;
    last_check_at: string | null;
    last_update_at: string | null;
    restart_pending: boolean;
  };
  last_download_success_at: string | null;
  last_backup_at: string | null;
  cookies: { present: boolean; uploaded_at: string | null };
  config: { max_parallel_downloads: number; public_url: string };
  jobs_active: number;
}

export type SpotifyImportStatus = "searching" | "review" | "imported";
export type SpotifySearchStatus = "pending" | "done" | "failed";
export type SpotifyCandidateSource = "search" | "known" | "link";

export interface ScoreBreakdown {
  title: number;
  artist: number;
  duration: number;
  channel: number;
  penalty: number;
}

export interface SpotifyCandidate {
  youtube_id: string;
  title: string;
  channel: string;
  duration_s: number | null;
  thumbnail_url: string | null;
  source: SpotifyCandidateSource;
  score: number;
  breakdown: ScoreBreakdown;
  penalty_words: string[];
  existing_track_id: number | null;
}

export interface SpotifyImportTrack {
  id: number;
  position: number;
  spotify_track_id: string | null;
  title: string;
  artists: string[];
  album: string | null;
  year: number | null;
  duration_ms: number | null;
  added_at: string | null;
  search_status: SpotifySearchStatus;
  error_code: string | null;
  query: string | null;
  candidates: SpotifyCandidate[];
  selected_youtube_id: string | null;
}

export interface SpotifyImport {
  id: number;
  source: "link" | "csv" | "file";
  url: string;
  name: string;
  spotify_playlist_id: string | null;
  cover_url: string | null;
  status: SpotifyImportStatus;
  total: number;
  searched: number;
  truncated: boolean;
  job_id: number | null;
  playlist_id: number | null;
  created_at: string;
}

/** What happens to a song of a file: it is there, its audio is in the file, it is loaded, or searched for. */
export type ExchangeWay = "known" | "audio" | "load" | "search" | "lost";
export type ExchangeWays = Partial<Record<ExchangeWay, number>>;

export type ExchangeFormat =
  | "homejam"
  | "m3u"
  | "csv"
  | "xspf"
  | "jspf"
  | "rekordbox"
  | "itunes"
  | "spotify"
  | "takeout"
  | "listenbrainz"
  | "lastfm"
  | "mixed";

export interface ExchangeList {
  index: number;
  name: string;
  songs: number;
  /** The user has a playlist with this name. */
  /** The playlist here that gets the songs, unless the user wants a new one. */
  target: string | null;
  ways: ExchangeWays;
}

export interface ExchangePreview {
  lists: ExchangeList[];
  likes: number;
  likes_ways: ExchangeWays;
  plays: number;
  plays_known: number;
  albums: number;
  artists: number;
  settings: boolean;
  radio: number;
  others: number;
  others_ways: ExchangeWays;
}

export interface ExchangeResult {
  songs: number;
  review: number;
  review_id: number | null;
  lost: number;
  playlists: number;
  extended: number;
  playlist_id: number | null;
  likes: number;
  plays: number;
  plays_left_out: number;
  /** Songs that count for the suggestions, whether they are in the library or not. */
  songs_heard: number;
  albums: number;
  albums_left_out: number;
  artists: number;
  settings: boolean;
}

/** A file that the user imports (`/api/exchange/import`). */
export interface ExchangeImport {
  id: string;
  name: string;
  status: "receiving" | "reading" | "ready" | "adding" | "done" | "failed";
  size: number;
  received: number;
  part_bytes: number;
  format: ExchangeFormat | null;
  preview: ExchangePreview | null;
  done: number;
  total: number;
  result: ExchangeResult | null;
  error_code: string | null;
}

export interface ExchangeExport {
  url: string;
  file_name: string;
  count: number;
  bytes: number;
}

export interface SpotifyImportDetail extends SpotifyImport {
  tracks: SpotifyImportTrack[];
}

export interface PartyAddedBy {
  kind: "user" | "guest";
  id: number;
  /** Null for an anonymous guest. */
  name: string | null;
}

export interface PartySpeaker {
  kind: Target["kind"];
  id: string;
  /** Who switched it on. */
  user_id: number;
  name: string;
  type: Target["type"];
  volume: number | null;
}

/** A song that could not be loaded and left the queue. */
export interface PartyFailure {
  id: number;
  title: string;
  code: string;
  added_by: PartyAddedBy | null;
}

export interface Party {
  id: string;
  host: UserRef;
  /** Last part of the address for guests; null: the party is internal. */
  link: string | null;
  members: UserRef[];
  invited: UserRef[];
  guests: { id: number; name: string | null }[];
  /** Whether guests may also add songs the server has to load first. */
  guests_online: boolean;
  /** The last one. */
  failure: PartyFailure | null;
  queue_revision: number;
  entry_id: number | null;
  track_id: number | null;
  next_entry_id: number | null;
  is_playing: boolean;
  position_ms: number;
  /** When position 0 of the track is heard, on the clock of `GET /api/time`; null while paused. */
  start_at_ms: number | null;
  /** The same clock when this was sent. */
  now_ms: number;
  /** The devices tick together from this moment on, and the music waits; null otherwise. */
  calibration_at_ms: number | null;
  duration_ms: number | null;
  /** The next entry begins this long before the end of the current one; above 0 the two fade. */
  overlap_ms: number;
  shuffle: boolean;
  repeat: RepeatMode;
  crossfade_s: number;
  speakers: PartySpeaker[];
}

export interface PartyInvitation {
  party_id: string;
  host: UserRef;
  member_count: number;
}

/** `GET /api/party`, the event `party` and the answer to every change. */
export interface PartyView {
  epoch: string;
  seq: number;
  party: Party | null;
  invitations: PartyInvitation[];
}

export interface PartyQueue {
  queue_revision: number;
  entries: { id: number; track: Track; added_by: PartyAddedBy | null }[];
}

export type PartyCommand =
  | { type: "add"; track_ids: number[]; at_front?: boolean; now?: boolean }
  | { type: "next" | "previous" | "jump" | "remove"; entry_id: number }
  | { type: "move"; entry_id: number; to_entry_id: number }
  | { type: "seek"; entry_id: number; position_ms: number }
  | { type: "clear"; part: "all" | "queued" | "context" }
  | { type: "calibrate" | "shuffle"; on: boolean }
  | { type: "repeat"; mode: RepeatMode }
  | { type: "crossfade"; seconds: number }
  | { type: "play" | "pause" };

export interface GuestTrack {
  id: number;
  youtube_id: string;
  title: string;
  artist: string;
  cover_id: string | null;
  duration_s: number | null;
}

/** A result of the online search of guests. */
export interface GuestSong {
  youtube_id: string;
  title: string;
  artist: string;
  thumbnail_url: string | null;
  duration_s: number | null;
}

export interface GuestEntry {
  id: number;
  /** It is still being loaded, and others play before it. */
  loading: boolean;
  track: GuestTrack;
  added_by: PartyAddedBy | null;
  mine: boolean;
}

/** `GET /api/party-guest`: what people without an account see. */
export interface GuestView {
  party_id: string;
  host_name: string;
  name: string | null;
  is_playing: boolean;
  position_ms: number;
  duration_ms: number;
  songs_left: number;
  /** Whether the online search is allowed. */
  online: boolean;
  /** The last own song that could not be loaded. */
  failure: PartyFailure | null;
  current: GuestEntry | null;
  upcoming: GuestEntry[];
}

export type Topic =
  | "library"
  | "playlists"
  | "likes"
  | "history"
  | "me"
  | "devices"
  | "jobs"
  | "spotify_imports"
  | "uploads"
  | "radio";

/** How often each topic changed since the server started. */
export type Versions = Partial<Record<Topic, number>>;

/** First event of every stream: the complete current state. */
export interface SyncEvent {
  epoch: string;
  stream_id: string;
  player: PlayerSession;
  devices: Device[];
  party: PartyView;
  versions: Versions;
}

/** Answer to `POST /api/events/alive`. */
export interface AliveAnswer {
  epoch: string;
  seq: number;
  party_seq: number;
  versions: Versions;
}

export type ChangedEvent = { by: string | null } & (
  | { topic: "playlists"; playlist_id: number }
  | { topic: "likes"; track_id: number; liked: boolean }
  | { topic: Exclude<Topic, "playlists" | "likes"> }
);

/** `cover_id` and `cover_color` are missing when the track is deleted. */
export interface TrackEvent extends Partial<Pick<Track, "cover_id" | "cover_color" | "source_audio">> {
  id: number;
  youtube_id: string;
  status: TrackStatus | "deleted";
}

export type ServerEvent =
  | { type: "job"; data: Job }
  | { type: "job_item"; data: { job_id: number; item: JobItem } }
  | { type: "track"; data: TrackEvent }
  | { type: "player"; data: PlayerSession }
  | { type: "party"; data: PartyView }
  | { type: "player_volume"; data: { volume: number | null; seq: number } }
  | { type: "changed"; data: ChangedEvent }
  | { type: "spotify_import"; data: SpotifyImport }
  | { type: "spotify_import_track"; data: { import_id: number; track: SpotifyImportTrack } };

/** The newest Android app that the server has. */
export interface AndroidApp {
  version_code: number;
  version_name: string;
  size_bytes: number;
}
