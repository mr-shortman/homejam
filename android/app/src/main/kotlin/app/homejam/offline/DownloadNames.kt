package app.homejam.offline

import app.homejam.net.Track
import java.text.Normalizer

/** The format of the downloads in a folder of the user. [BEST] is FLAC for the songs that have it. */
enum class SongFormat { AAC, BEST, MP3 }

/** The folders without a name of their own. */
class FolderNames(val liked: String, val singles: String)

/**
 * What downloads are called in a folder of the user, so that they are found without this app: a folder for each list, and in it
 * "Artist - Title". The same as `frontend/src/offline/names.ts`, see `shared/download-names.json`.
 */
object DownloadNames {
    /** File systems allow 255 bytes, and there are endings and numbers. */
    private const val MAX_BYTES = 180
    private val FORBIDDEN = Regex("[<>:\"/\\\\|?*\\x00-\\x1f\\x7f]")
    private val SPACES = Regex("[\\s\\u00a0\\u2000-\\u200a\\u202f\\u3000]+")
    private val DOTS = Regex("^\\.+")

    /** Windows cannot open these, also with an ending. */
    private val RESERVED = Regex("(?:con|prn|aux|nul|com\\d|lpt\\d)(?:\\..*)?", RegexOption.IGNORE_CASE)

    /** The path of every file the user wants, `Folder/Artist - Title.m4a`. The older one of two equal names keeps it. */
    fun paths(sources: List<OfflineSource>, format: SongFormat, names: FolderNames): Map<String, Track> {
        class Songs(val order: Int, val id: Long, val name: String, val tracks: List<Track>)
        val (singles, lists) = sources.partition(OfflineSource::isSingle)
        val all = lists.map {
            val id = it.key.substringAfter(':', "0").toLongOrNull() ?: 0
            when {
                it.key == OfflineSource.LIKED -> Songs(0, id, names.liked, it.tracks)
                it.key.startsWith("album:") -> Songs(3, id, listOfNotNull(it.album?.artist?.name, it.name).joinToString(" - "), it.tracks)
                else -> Songs(2, id, it.name, it.tracks)
            }
        } + if (singles.isEmpty()) emptyList() else listOf(Songs(1, 0, names.singles, singles.flatMap(OfflineSource::tracks)))
        val folders = mutableSetOf<String>()
        return buildMap {
            for (list in all.sortedWith(compareBy(Songs::order, Songs::id))) {
                val folder = free(list.name, folders)
                val taken = mutableSetOf<String>()
                for (track in list.tracks.filter(Track::isReady).distinctBy(Track::id).sortedBy(Track::id)) {
                    put("$folder/${free("${track.artist.name} - ${track.title}", taken)}.${ending(track, format)}", track)
                }
            }
        }
    }

    private fun ending(track: Track, format: SongFormat) = when {
        format == SongFormat.MP3 -> "mp3"
        format == SongFormat.BEST && track.sourceAudio?.flac == true -> "flac"
        else -> "m4a"
    }

    /** With a number when something else has the name. Most drives of players do not tell "a" from "A". */
    private fun free(text: String, taken: MutableSet<String>): String {
        val plain = safe(text)
        return generateSequence(1) { it + 1 }.map { if (it == 1) plain else "$plain ($it)" }.first { taken.add(it.lowercase()) }
    }

    /** One part of a path that Linux, macOS, Windows and network drives accept. */
    private fun safe(text: String): String {
        var name = Normalizer.normalize(text, Normalizer.Form.NFC).replace(FORBIDDEN, "_").replace(SPACES, " ").trim()
        name = withoutEnd(name.replace(DOTS) { "_".repeat(it.value.length) })
        if (name.toByteArray().size > MAX_BYTES) {
            var bytes = 0
            var end = 0
            while (end < name.length) {
                val letter = String(Character.toChars(name.codePointAt(end)))
                bytes += letter.toByteArray().size
                if (bytes > MAX_BYTES) break
                end += letter.length
            }
            name = withoutEnd(name.take(end))
        }
        return if (name.isEmpty() || RESERVED.matches(name)) "_$name" else name
    }

    private fun withoutEnd(name: String) = name.trimEnd('.', ' ')
}
