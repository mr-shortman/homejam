package app.homejam.net

import java.time.LocalDate
import java.time.ZoneOffset
import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.nullable
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNamingStrategy

/** What the server sends and gets: snake_case names. */
val ApiJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    // A value of a newer server becomes the default.
    coerceInputValues = true
    namingStrategy = JsonNamingStrategy.SnakeCase
}

// The types of the API, limited to what the app uses. Mirror of `frontend/src/lib/types.ts`.

@Serializable
data class UserRef(val id: Long, val username: String)

@Serializable
data class Me(
    val id: Long,
    val username: String,
    val role: String = "user",
    val theme: String = "system",
    val color: String = "cover",
    val normalizeVolume: Boolean = true,
    /** 0 is off. */
    val crossfadeS: Int = 0,
    val importPrivate: Boolean = false,
    /** Whether the radios stand among the playlists. */
    val showRadios: Boolean = true,
    /** The smart shuffle adds one song after this many of the list. */
    val smartShuffleEvery: Int = 3,
    /** The server has the explore page and goes on with lists; older ones do not. */
    val canExplore: Boolean = false,
    /** The server has [MediaPath.file]; older ones do not. */
    val hasSongFiles: Boolean = false,
    /** A node can send songs directly, see [DirectSongs]. */
    val directSongs: Boolean = false,
)

/** A node that this device can prefer for its songs. */
@Serializable
data class SongNode(val id: Long, val name: String, val ready: Boolean = true)

@Serializable
data class Login(val token: String, val user: Me)

@Serializable
data class ArtistRef(val id: Long, val name: String)

@Serializable
data class AlbumRef(val id: Long, val title: String)

/** OKLCH hue in degrees and how colorful the cover is, from 0 (gray) to 1. */
@Serializable
data class CoverColor(val hue: Double, val saturation: Double)

@Serializable
data class TrackCut(val sourceId: String)

@Serializable
data class SourceAudio(
    val codec: String,
    val bitrateKbps: Int? = null,
    val sampleRate: Int? = null,
    val bitDepth: Int? = null,
    val channels: Int? = null,
    val sizeBytes: Long,
    val lossless: Boolean,
    val flac: Boolean,
) {
    val format: String
        get() = listOfNotNull(
            codec.uppercase(), bitDepth?.let { "$it bit" }, sampleRate?.let { "$it Hz" }, bitrateKbps?.let { "$it kbps" },
        ).joinToString(" · ")
}

@Serializable
data class Track(
    val id: Long,
    val youtubeId: String,
    val title: String,
    val artist: ArtistRef,
    val album: AlbumRef? = null,
    /** The other artists; missing in what a device stored before 2026-12-28 and in older servers. */
    val guests: List<ArtistRef> = emptyList(),
    val year: Int? = null,
    val durationS: Int? = null,
    val status: String = "ready",
    /** Read [cover] instead: this one is missing in what a device stored before 2026-12-24 and in older servers. */
    val coverId: String? = null,
    val hasCover: Boolean = false,
    val coverColor: CoverColor? = null,
    val gainDb: Double? = null,
    val liked: Boolean = false,
    /** Missing in what a device stored long ago. */
    val addedAt: String? = null,
    val soundcloudUrl: String? = null,
    val uploaded: Boolean = false,
    val cut: TrackCut? = null,
    val private: Boolean = false,
    /** Loaded by the radio; it disappears unless the user keeps it. */
    val temporary: Boolean = false,
    val canDelete: Boolean = false,
    val canMakePrivate: Boolean = false,
    val sourceAudio: SourceAudio? = null,
    val streamCodec: String? = null,
    val streamBitrateKbps: Int? = null,
    val recordingId: String? = null,
    val isrc: String? = null,
) {
    val isReady: Boolean get() = status == "ready"
    val artists: List<ArtistRef> get() = listOf(artist) + guests
    val artistNames: String get() = artists.joinToString(", ", transform = ArtistRef::name)

    /** The id of the picture it shows ([MediaPath.cover]). */
    val cover: String? get() = coverId ?: youtubeId.takeIf { hasCover }
    val durationMs: Long get() = (durationS ?: 0) * 1000L

    /** Where it comes from; null for an own file. */
    val sourceUrl: String?
        get() = if (uploaded) null else soundcloudUrl ?: youtubeUrl(cut?.sourceId ?: youtubeId)

    companion object {
        /** Stands in for a track the server no longer knows, so that queue and index still match. */
        fun placeholder(id: Long) = Track(id, "", "–", ArtistRef(0, "–"), status = "failed")
    }
}

fun youtubeUrl(youtubeId: String): String = "https://www.youtube.com/watch?v=$youtubeId"

@Serializable
data class Page<T>(val items: List<T>, val nextCursor: String? = null)

/** A cover on the server that suits a track; [kind] is `original`, `album` or `current`. */
@Serializable
data class CoverChoice(val coverId: String, val kind: String, val title: String)

/** A cover on YouTube Music; [kind] is `album`, `ep`, `single` or `song`. */
@Serializable
data class FoundCover(val url: String, val kind: String, val title: String, val artist: String = "", val year: Int? = null)

@Serializable
data class Artist(val id: Long, val name: String, val trackCount: Int = 0, val favorite: Boolean = false)

@Serializable
data class ArtistDetail(
    val id: Long,
    val name: String,
    val trackCount: Int = 0,
    val albums: List<Album> = emptyList(),
    val appearsOn: List<Album> = emptyList(),
    val tracks: List<Track> = emptyList(),
    /** Its new releases are downloaded. Null: the server is too old for that. */
    val favorite: Boolean? = null,
)

@Serializable
data class Album(
    val id: Long,
    val title: String,
    val year: Int? = null,
    val artist: ArtistRef,
    val trackCount: Int = 0,
    /** A cover id ([Track.cover]); the name is older than those. */
    val coverYoutubeId: String? = null,
    val favorite: Boolean = false,
)

@Serializable
data class AlbumDetail(
    val id: Long,
    val title: String,
    val year: Int? = null,
    val artist: ArtistRef,
    val trackCount: Int = 0,
    val coverYoutubeId: String? = null,
    val favorite: Boolean = false,
    val tracks: List<Track> = emptyList(),
    val durationS: Int = 0,
) {
    val album: Album get() = Album(id, title, year, artist, tracks.size, coverYoutubeId, favorite)
}

@Serializable
data class Playlist(
    val id: Long,
    val name: String,
    val description: String = "",
    val visibility: String = "private",
    val owner: UserRef,
    val trackCount: Int = 0,
    val durationS: Int = 0,
    val coverYoutubeIds: List<String> = emptyList(),
    val hasCustomCover: Boolean = false,
    val followed: Boolean = false,
    val isOwner: Boolean = false,
    val canAdd: Boolean = false,
    val canReorder: Boolean = false,
    val updatedAt: String = "",
    val createdAt: String = "",
    /** When this user last heard a song out of it, null: never. */
    val lastPlayedAt: String? = null,
)

@Serializable
data class PlaylistEntry(
    val track: Track,
    val position: Int = 0,
    val addedAt: String = "",
    val canRemove: Boolean = false,
)

@Serializable
data class PlaylistDetail(
    val id: Long,
    val name: String,
    val description: String = "",
    val visibility: String = "private",
    val owner: UserRef,
    val trackCount: Int = 0,
    val durationS: Int = 0,
    val coverYoutubeIds: List<String> = emptyList(),
    val hasCustomCover: Boolean = false,
    val followed: Boolean = false,
    val isOwner: Boolean = false,
    val canAdd: Boolean = false,
    val canReorder: Boolean = false,
    val updatedAt: String = "",
    val createdAt: String = "",
    val lastPlayedAt: String? = null,
    val entries: List<PlaylistEntry> = emptyList(),
) {
    val tracks: List<Track> get() = entries.map(PlaylistEntry::track)
    val playlist: Playlist
        get() = Playlist(
            id, name, description, visibility, owner, trackCount, durationS, coverYoutubeIds, hasCustomCover, followed,
            isOwner, canAdd, canReorder, updatedAt, createdAt, lastPlayedAt,
        )
}

/** A playlist of the library that has a certain track. */
@Serializable
data class TrackPlaylist(val playlistId: Long, val canRemove: Boolean = false)

@Serializable
data class AddedTracks(val added: Int = 0, val skipped: Int = 0)

@Serializable
data class PlaylistMerge(val playlist: Playlist, val added: Int = 0, val skipped: Int = 0)

/** Something the user heard last, grouped by where it came from. The field with the name of the [type] is set; `liked` has none. */
@Serializable
data class RecentItem(
    val type: String,
    val playlist: Playlist? = null,
    val album: Album? = null,
    val radio: RadioRef? = null,
    val track: Track? = null,
) {
    val key: String get() = "$type-${playlist?.id ?: album?.id ?: radio?.seedTrackId ?: track?.id}"

    companion object {
        const val LIKED = "liked"
    }
}

/** With the cover of the song that was heard last. */
@Serializable
data class RecentArtist(val id: Long, val name: String, val coverId: String? = null)

/** What sounds like a song the user heard. */
@Serializable
data class SimilarRow(val seed: Track, val tracks: List<Track> = emptyList())

/** What came out lately of an artist the user likes. */
@Serializable
data class NewRelease(
    val browseId: String,
    val title: String,
    val artists: List<String> = emptyList(),
    val kind: String = "album",
    val thumbnailUrl: String? = null,
    /** The album of the library with all of its songs. */
    val albumId: Long? = null,
)

@Serializable
data class HomeData(
    val recent: List<RecentItem> = emptyList(),
    val recentArtists: List<RecentArtist> = emptyList(),
    val recentlyAdded: List<Track> = emptyList(),
    val newReleases: List<NewRelease> = emptyList(),
    val playlists: List<Playlist> = emptyList(),
    val rediscover: List<Track> = emptyList(),
    val similar: List<SimilarRow> = emptyList(),
    /** Of the library, but not heard for a month. */
    val albums: List<Album> = emptyList(),
    val unheard: List<Track> = emptyList(),
    /** Good songs to begin a radio with. */
    val radioSongs: List<Track> = emptyList(),
    /** Pictures for the card that leads to the explore page; null: the server does not have that page yet. */
    val exploreCovers: List<String>? = null,
) {
    val isEmpty: Boolean
        get() = recent.isEmpty() && recentlyAdded.isEmpty() && playlists.isEmpty() && rediscover.isEmpty()
}

// --- radio -------------------------------------------------------------------------------------------------

@Serializable
data class RadioEntry(
    val youtubeId: String,
    val title: String,
    val artists: List<String> = emptyList(),
    val thumbnailUrl: String? = null,
    /** `waiting`, `loading` or `ready`. */
    val state: String = "waiting",
    /** Not in the library when it was suggested. */
    val new: Boolean = false,
    /** `heard`, `skipped` or null. */
    val result: String? = null,
    /** As soon as the song can be played. */
    val track: Track? = null,
)

@Serializable
data class Radio(
    /** The track it began with; also the id of the player context. */
    val seedTrackId: Long,
    val title: String,
    val artist: String = "",
    /** The suggestions are still being looked for. */
    val starting: Boolean = false,
    /** So are the ones the user asked for with "More songs". */
    val extending: Boolean = false,
    /** So are other songs, after the user chose a mood or skipped several. */
    val renewing: Boolean = false,
    /** One of [MOODS]: what it sounds like compared with its song. */
    val mood: String = MOODS.first(),
    /** The song was analyzed, so that a mood can be chosen. False as well when the server knows no moods yet. */
    val hasMoods: Boolean = false,
    /** So many songs, the first one included, are not in the library. Null: the server cannot keep or extend a whole radio yet. */
    val unkept: Int? = null,
    /** `youtube_blocked`, `youtube_unavailable`, `no_match`, `no_songs` or null. */
    val notice: String? = null,
    /** The user does not want to see it among the playlists. */
    val hidden: Boolean = false,
    /** Always the first song, not one of the entries; null when it was deleted. */
    val seed: Track? = null,
    /** In the order they play, then those that wait. */
    val entries: List<RadioEntry> = emptyList(),
) {
    val path get() = path(seedTrackId)

    /** All songs of its page. The first one can come from another radio, and can be kept as well then. */
    val songs: List<RadioEntry>
        get() {
            val first = seed?.let { RadioEntry(it.youtubeId, it.title, it.artists.map(ArtistRef::name), state = "ready", new = it.temporary, track = it) }
            return (listOfNotNull(first) + entries).distinctBy(RadioEntry::youtubeId)
        }

    /**
     * The queue that plays [track], and its place in there. Only what the server already handed over: songs of the library that
     * still wait would fill the queue, and nothing new would be loaded.
     */
    fun startAt(track: Track): Pair<List<Track>, Int> {
        val tracks = playable(track)
        return tracks to tracks.indexOfFirst { it.id == track.id }
    }

    /** Goes on after what was heard already, or begins with the song of the radio. */
    fun goOn(): Pair<List<Track>, Int> {
        val begun = entries.any { it.result != null }
        val left = entries.filter { it.track != null && it.result == null }
        val next = (left.firstOrNull { it.state == "ready" } ?: left.firstOrNull())?.track
        if (begun && next != null) return startAt(next)
        // All of them were heard: only the first song, so that new ones follow it.
        return (if (begun) playable().take(1) else playable()) to 0
    }

    private fun playable(also: Track? = null): List<Track> =
        listOfNotNull(seed) + entries.filter { it.state == "ready" || it.track?.id == also?.id }.mapNotNull(RadioEntry::track)

    companion object {
        /** Starts one. */
        const val START = "/api/radio"

        val MOODS = listOf("same", "sadder", "happier", "calmer", "harder")

        fun path(seedTrackId: Long) = "${RadioRef.PATH}/$seedTrackId"
    }
}

/** A radio among the playlists, the last one started first. */
@Serializable
data class RadioRef(val seedTrackId: Long, val seed: Track) {
    companion object {
        const val PATH = "/api/radios"
    }
}

// --- search and imports ------------------------------------------------------------------------------------

@Serializable
data class SearchResult(
    val tracks: List<Track> = emptyList(),
    val artists: List<Artist> = emptyList(),
    val albums: List<Album> = emptyList(),
    val playlists: List<Playlist> = emptyList(),
) {
    val isEmpty: Boolean get() = tracks.isEmpty() && artists.isEmpty() && albums.isEmpty() && playlists.isEmpty()
}

/** `status`: `ready`, `not_analyzed`, `not_ready` or `off`. */
@Serializable
data class SoundSearchResult(val status: String = "ready", val tracks: List<Track> = emptyList())

@Serializable
data class SimilarTracks(val analyzed: Boolean = true, val items: List<Track> = emptyList())

@Serializable
data class YtMusicTrack(
    val youtubeId: String? = null,
    val title: String,
    val artists: List<String> = emptyList(),
    val album: String? = null,
    val durationS: Int? = null,
    val thumbnailUrl: String? = null,
    val existingTrackId: Long? = null,
    /** Only in lists of the explore page: the song of the library, which plays without being loaded. */
    val track: Track? = null,
) {
    val isAvailable: Boolean get() = youtubeId != null || track != null
}

@Serializable
data class YtMusicRelease(
    val browseId: String,
    val title: String,
    val artists: List<String> = emptyList(),
    val kind: String = "album",
    val year: Int? = null,
    val thumbnailUrl: String? = null,
    /** On the page of an artist: whether the library has `all` or `some` of its songs. Older servers do not say it. */
    val imported: String? = null,
) {
    val isImported: Boolean get() = imported == "all"
}

@Serializable
data class YtMusicAlbum(
    val browseId: String,
    val title: String,
    val artists: List<String> = emptyList(),
    val year: Int? = null,
    val thumbnailUrl: String? = null,
    val tracks: List<YtMusicTrack> = emptyList(),
)

@Serializable
data class YtMusicArtistRef(val channelId: String, val name: String, val thumbnailUrl: String? = null)

@Serializable
data class YtMusicArtist(
    val channelId: String,
    val name: String,
    val releases: List<YtMusicRelease> = emptyList(),
    val maxImportReleases: Int = 0,
    /** There are more releases than the server lists. */
    val truncated: Boolean = false,
) {
    /** What the library does not have completely, albums first. */
    val missing: List<String>
        get() = releases.filter { !it.isImported }.sortedBy { listOf("album", "ep", "single").indexOf(it.kind) }.map { it.browseId }

    /** Everything that is missing, as far as one import can take it. */
    val preselected: Set<String> get() = missing.take(maxImportReleases).toSet()
    val isComplete: Boolean get() = missing.isEmpty() && releases.isNotEmpty()
}

@Serializable
data class YtMusicSearchResult(
    val songs: List<YtMusicTrack> = emptyList(),
    val albums: List<YtMusicRelease> = emptyList(),
    val artists: List<YtMusicArtistRef> = emptyList(),
) {
    val isEmpty: Boolean get() = songs.isEmpty() && albums.isEmpty() && artists.isEmpty()
}

// --- explore -----------------------------------------------------------------------------------------------

@Serializable
data class Explore(
    /** The songs and artists of today are still being looked for; the topic `radio` says when they are there. */
    val loading: Boolean = false,
    /** The error code of why there are none today. */
    val problem: String? = null,
    val songs: List<YtMusicTrack> = emptyList(),
    val artists: List<NewArtist> = emptyList(),
    val releases: List<NewRelease> = emptyList(),
    /** The mixes of today, the list of this week and the one of last week. */
    val lists: List<ExploreList> = emptyList(),
    /** They are being made; the rest is there already. */
    val listsLoading: Boolean = false,
)

/** A mix of the day ([number] counts from 1), or the new songs of the week that begins at [day]. */
@Serializable
data class ExploreList(
    val id: Long,
    val kind: String,
    val day: String,
    val number: Int = 0,
    /** Some artists it is about. */
    val artists: List<String> = emptyList(),
    /** Pictures of up to four songs. */
    val covers: List<String> = emptyList(),
    /** Only on its own page. */
    val songs: List<YtMusicTrack> = emptyList(),
) {
    val isDay: Boolean get() = kind == "day"

    /** The days of the server are those of UTC. */
    fun isOfLastWeek(today: LocalDate = LocalDate.now(ZoneOffset.UTC)): Boolean =
        !isDay && !LocalDate.parse(day).plusDays(7).isAfter(today)
}

@Serializable
data class NewArtist(
    val channelId: String,
    val name: String,
    val thumbnailUrl: String? = null,
    /** The artist of the user it is similar to. */
    val similarTo: String = "",
    val songs: List<YtMusicTrack> = emptyList(),
)

@Serializable
data class MoodGroup(val title: String, val moods: List<Mood> = emptyList())

@Serializable
data class Mood(val id: String, val title: String)

@Serializable
data class MoodPage(val title: String, val groups: List<MixGroup> = emptyList())

@Serializable
data class MixGroup(val title: String, val mixes: List<MixRef> = emptyList())

@Serializable
data class MixRef(val id: String, val title: String, val thumbnailUrl: String? = null)

@Serializable
data class Mix(
    val id: String,
    val title: String,
    val description: String? = null,
    val thumbnailUrl: String? = null,
    val songs: List<YtMusicTrack> = emptyList(),
)

/** A regular YouTube video in the search. */
@Serializable
data class YoutubeVideo(
    val youtubeId: String,
    val title: String,
    val channel: String = "",
    val durationS: Int? = null,
    val thumbnailUrl: String? = null,
    val existingTrackId: Long? = null,
)

/** A song on SoundCloud in the search. */
@Serializable
data class SoundcloudTrack(
    val url: String,
    val title: String,
    val channel: String = "",
    val durationS: Int? = null,
    val thumbnailUrl: String? = null,
    val existingTrackId: Long? = null,
)

/** A search result to play at once: what the search said about it, so that the server has to ask nobody again. */
@Serializable
data class InstantSong(
    val url: String,
    val title: String,
    /** Only of a song of YouTube Music; the server takes the title of a video apart. */
    val artists: List<String> = emptyList(),
    val album: String? = null,
    val channel: String = "",
    val durationS: Int? = null,
    /** This tap was asked about before, and the song was still loading. */
    val again: Boolean = false,
    /** The songs after it in a list; the server adds them to the queue. null: it plays alone. */
    val then: List<NextSong>? = null,
) {
    fun isSource(track: Track): Boolean = track.sourceUrl == url

    companion object {
        /** null when the song is not available. */
        fun of(song: YtMusicTrack): InstantSong? =
            song.youtubeId?.let { InstantSong(youtubeUrl(it), song.title, song.artists, song.album, durationS = song.durationS) }
    }
}

@Serializable
data class NextSong(
    val youtubeId: String? = null,
    val title: String,
    val artists: List<String>,
    val album: String? = null,
    val durationS: Int? = null,
    /** Instead of the source, for a song of the library. */
    val trackId: Long? = null,
) {
    companion object {
        /** The server takes no more. */
        private const val MOST = 200

        /** What plays after the song at [index]: the rest of the list, or with the shuffle all others. */
        fun after(index: Int, songs: List<YtMusicTrack>, shuffle: Boolean): List<NextSong> =
            songs.filterIndexed { at, _ -> at > index || shuffle && at != index }.mapNotNull { song ->
                if (!song.isAvailable || song.artists.isEmpty()) return@mapNotNull null
                val id = song.youtubeId.takeIf { song.track == null }
                NextSong(id, song.title, song.artists, song.album, song.durationS, song.track?.id)
            }.take(MOST)
    }
}

@Serializable
data class VideoPreview(
    val youtubeId: String,
    val title: String,
    val artist: String,
    val durationS: Int? = null,
    val thumbnailUrl: String? = null,
    val existingTrackId: Long? = null,
)

@Serializable
data class PlaylistPreview(val title: String, val channel: String = "", val count: Int = 0)

/** `kind`: `needs_choice`, `video` or `playlist`. */
@Serializable
data class ImportPreview(val kind: String, val video: VideoPreview? = null, val playlist: PlaylistPreview? = null)

@Serializable
data class Job(
    val id: Long,
    val title: String,
    val status: String,
    val total: Int = 0,
    val done: Int = 0,
    val failed: Int = 0,
    val skipped: Int = 0,
    val unresolved: Int = 0,
    val playlistId: Long? = null,
    val createdAt: String = "",
    val private: Boolean = false,
) {
    val isActive: Boolean get() = status == "queued" || status == "running"
    val loading: Int get() = if (isActive) maxOf(0, total - done - failed - skipped) else 0
}

@Serializable
data class JobItem(
    val id: Long,
    val title: String,
    val status: String,
    /** Percent. */
    val progress: Double = 0.0,
    val errorCode: String? = null,
)

@Serializable
data class JobDetail(
    val id: Long,
    val title: String,
    val status: String,
    val total: Int = 0,
    val done: Int = 0,
    val failed: Int = 0,
    val unresolved: Int = 0,
    val playlistId: Long? = null,
    val items: List<JobItem> = emptyList(),
) {
    val isActive: Boolean get() = status == "queued" || status == "running"
}

// --- player ------------------------------------------------------------------------------------------------

@Serializable
enum class Repeat {
    @SerialName("off")
    OFF,

    @SerialName("all")
    ALL,

    @SerialName("one")
    ONE,
}

@Serializable
data class PlayerContext(val type: String? = null, val id: Long? = null) {
    companion object {
        /** The id is the one of the track it began with. */
        const val RADIO = "radio"

        /** Songs from outside the library, which the server adds one after the other; the id is that of the first one. */
        const val EXPLORE = "explore"
    }
}

@Serializable
data class Target(
    /** `client` or `output`. */
    val kind: String,
    val id: String,
    val deviceId: String? = null,
    val name: String = "",
    val type: String = "",
    val volume: Float? = null,
    /** All speakers that play together, the one in [id] first. Older servers only know one. */
    val speakers: List<SpeakerRef> = emptyList(),
) {
    fun plays(device: Device): Boolean =
        kind == device.kind && (id == device.id || kind == "output" && speakers.any { it.id == device.id })
}

@Serializable
data class SpeakerRef(val id: String, val name: String = "")

/** Who hears music on a speaker, of the error `speaker_in_use`. */
@Serializable
data class SpeakerUse(val name: String, val user: String)

@Serializable
data class Device(
    val kind: String,
    val id: String,
    val deviceId: String? = null,
    val name: String = "",
    val type: String = "",
    val volume: Float? = null,
    val online: Boolean = false,
    val active: Boolean = false,
    /** Whether it can be a speaker of a party. */
    val party: Boolean = false,
    /** Speakers with the same one can play together; null: only alone. */
    val groupKey: String? = null,
)

@Serializable
data class PlayerSession(
    /** New at every start of the server. */
    val epoch: String,
    /** Which of two states of one epoch is newer. */
    val seq: Long,
    val revision: Long,
    val queueRevision: Long,
    val index: Int,
    val trackId: Long? = null,
    val context: PlayerContext = PlayerContext(),
    val shuffle: Boolean = false,
    /** Only together with [shuffle]. */
    val smartShuffle: Boolean = false,
    val repeat: Repeat = Repeat.OFF,
    val isPlaying: Boolean = false,
    val positionMs: Long = 0,
    val positionRevision: Long = 0,
    val durationMs: Long? = null,
    val active: Target? = null,
    /** The device that was asked to take over the music and has not answered yet. */
    val pending: Target? = null,
    val notice: String? = null,
    val noticeName: String? = null,
)

@Serializable
data class PlayerQueue(
    val queueRevision: Long,
    val queue: List<Long>,
    val originalQueue: List<Long>? = null,
    /** Positions of what the user queued. */
    val queued: List<Int> = emptyList(),
)

/** First event of every stream: the complete current state. */
@Serializable
data class SyncEvent(
    val epoch: String,
    val streamId: String,
    val player: PlayerSession,
    val versions: Map<String, Long> = emptyMap(),
    val party: PartyView? = null,
)

/** Answer to `POST /api/events/alive`. */
@Serializable
data class AliveAnswer(
    val epoch: String,
    val seq: Long,
    val versions: Map<String, Long> = emptyMap(),
    val partySeq: Long? = null,
)

@Serializable
data class ChangedEvent(val topic: String, val trackId: Long? = null, val liked: Boolean? = null)

// --- party -------------------------------------------------------------------------------------------------

@Serializable
data class PartyAddedBy(
    /** `user` or `guest`. */
    val kind: String,
    val id: Long,
    /** Missing for an anonymous guest. */
    val name: String? = null,
)

@Serializable
data class PartySpeaker(
    val kind: String,
    val id: String,
    /** Who switched it on. */
    val userId: Long = 0,
    val name: String = "",
    val type: String = "",
    val volume: Float? = null,
)

@Serializable
data class PartyGuest(val id: Long, val name: String? = null)

/** A song that could not be loaded and left the queue. */
@Serializable
data class PartyFailure(val id: Long, val title: String, val code: String, val addedBy: PartyAddedBy? = null)

@Serializable
data class Party(
    val id: String,
    val host: UserRef,
    /** Last part of the address for guests; missing when the party is internal. */
    val link: String? = null,
    val members: List<UserRef> = emptyList(),
    val invited: List<UserRef> = emptyList(),
    val guests: List<PartyGuest> = emptyList(),
    /** Whether guests may also add songs the server has to load first. Older servers do not say it. */
    val guestsOnline: Boolean? = null,
    /** The last one. */
    val failure: PartyFailure? = null,
    val queueRevision: Long,
    val entryId: Long? = null,
    val nextEntryId: Long? = null,
    val isPlaying: Boolean = false,
    val positionMs: Long = 0,
    /** When position 0 of the track is heard, on the clock of `GET /api/time`; missing while paused. */
    val startAtMs: Double? = null,
    /** The same clock when this was sent. */
    val nowMs: Double = 0.0,
    val durationMs: Long? = null,
    /** The next entry begins this long before the end of the current one; above 0 the two fade. */
    val overlapMs: Double = 0.0,
    val shuffle: Boolean = false,
    val repeat: Repeat = Repeat.OFF,
    val crossfadeS: Int = 0,
    /** The speakers tick for matching them by ear, the music waits meanwhile. */
    val calibrationAtMs: Double? = null,
    val speakers: List<PartySpeaker> = emptyList(),
) {
    /** Nothing is left to play, so the next song that is there starts. */
    val isIdle: Boolean get() = !isPlaying && (entryId == null || positionMs >= (durationMs ?: Long.MAX_VALUE))
}

@Serializable
data class PartyInvitation(val partyId: String, val host: UserRef)

@Serializable
data class PartyView(
    val epoch: String,
    val seq: Long,
    val party: Party? = null,
    val invitations: List<PartyInvitation> = emptyList(),
    /** Only in the answer to a command. */
    val added: Int? = null,
    /** Only after adding a song that a search found: whether the server has to load it first. */
    val loading: Boolean = false,
)

@Serializable
data class PartyEntry(
    val id: Long,
    val track: Track,
    /** Missing: it came with the queue of the host. */
    val addedBy: PartyAddedBy? = null,
)

@Serializable
data class PartyQueue(val queueRevision: Long, val entries: List<PartyEntry> = emptyList())

@Serializable
data class ServerTime(val epoch: String, val nowMs: Double)

/** The answer as [T]; an answer that does not fit counts as an error of the server. */
fun <T> decode(serializer: KSerializer<T>, text: String): T = try {
    ApiJson.decodeFromString(serializer, text)
} catch (_: IllegalArgumentException) {
    throw ApiException(200, "unknown_error")
}

/** The newest version of this app that the server has. */
@Serializable
data class AndroidApp(val versionCode: Int, val versionName: String, val sizeBytes: Long)
