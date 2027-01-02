package app.homejam.offline

import app.homejam.net.AppJson
import java.io.File
import java.io.IOException
import java.io.OutputStream
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.MapSerializer
import kotlinx.serialization.builtins.serializer

/**
 * A track the user wants on this device. [paths] are those of [DownloadNames] in a folder of the user; empty while the server
 * makes no files with tags, then the song is called there as in the app.
 */
@Serializable
data class Download(val id: Long, val youtubeId: String, val coverId: String? = null, val paths: List<String> = emptyList())

/**
 * Downloads on the device: the songs in a [SongPlace], and always in the app `covers/{cover_id}_{size}.jpg`, the lists of
 * the user (`state.json`), the tracks that should be here (`wanted.json`) and which song a file in a folder of the user is
 * (`names.json`). A file is written next to its place and renamed, so whatever has its final name is complete.
 *
 * The first place takes new songs. A song that is here under another path or in an earlier place is copied, and what is not
 * wanted goes only when its song is complete under the new paths. So everything plays all the time, and a move may stop at any
 * time.
 */
class OfflineFiles(private val root: File, places: List<SongPlace> = emptyList(), private val remember: (List<String>) -> Unit = {}) {
    private class Song(val place: SongPlace, val path: String, val size: Long)

    private val covers = File(root, "covers")
    private val state = File(root, "state.json")
    private val wanted = File(root, "wanted.json")
    private val names = File(root, "names.json")
    private val app = places.find { it.id == AppPlace.ID } ?: AppPlace(File(root, "audio"))

    @Volatile
    private var places: List<SongPlace> = places.ifEmpty { listOf(app) }

    /** The player asks for every request it makes, so it is kept in memory. By YouTube id, those of the current place first. */
    @Volatile
    private var songs: Map<String, List<Song>> = emptyMap()

    @Volatile
    private var downloads: List<Download>? = null

    /** YouTube ids by path, by the id of the place. */
    private var named: Map<String, Map<String, String>> = readNames()

    /** Whether the current place can be reached. */
    @Volatile
    var reachable = true
        private set

    /** The places that can be reached. */
    @Volatile
    private var reached: Set<String> = emptySet()

    /** Songs and earlier places with trouble; the next start of the app tries them again. */
    private val stuck = mutableSetOf<String>()
    private val moving = Any()

    init {
        covers.mkdirs()
        rescan()
    }

    /** Where new songs go. */
    val place: SongPlace get() = places.first()

    /** Looks at the places again: the card may be gone, or back. */
    @Synchronized
    fun rescan() {
        val lists = places.map { it to it.list() }
        reachable = lists.first().second != null
        reached = lists.filter { it.second != null }.map { it.first.id }.toSet()
        val found = mutableMapOf<String, MutableList<Song>>()
        for ((place, sizes) in lists) for ((path, size) in sizes.orEmpty()) {
            val id = named[place.id]?.get(path) ?: path.removeSuffix(SongPlace.AUDIO).takeIf { it != path && valid(it) } ?: continue
            found.getOrPut(id, ::mutableListOf) += Song(place, path, size)
        }
        songs = found
    }

    /** Uses [next] from now on. */
    @Synchronized
    fun use(next: SongPlace) {
        stuck.clear()
        change(listOf(next) + places.filter { it.id != next.id })
        rescan()
    }

    /** Uses the storage of the app from now on. */
    fun useApp() = use(app)

    /** The folder that was made in what the user picked before, for example to go back to it. */
    @Synchronized
    fun findPlace(matches: (SongPlace) -> Boolean): SongPlace? = places.find { matches(it) && it.list() != null }

    /** Forgets a place without touching it. */
    @Synchronized
    fun drop(place: SongPlace) = change(places.filter { it === places.first() || it.id != place.id })

    fun placeIds(): List<String> = places.map(SongPlace::id)

    private fun change(next: List<SongPlace>) {
        places = next
        remember(next.map(SongPlace::id))
    }

    /** Whether there is something to do that needs no network. */
    fun hasToMove(): Boolean {
        if (!reachable) return false
        val earlier = places.drop(1).filter { it.id in reached && it.id !in stuck }
        val wanted = readWanted().associateBy(Download::youtubeId)
        val busy = mutableSetOf<String>()
        for ((id, copies) in songs) {
            val track = wanted[id]
            val missing = track?.let(::missingPaths).orEmpty()
            if (track != null && id !in stuck && missing.any { sourceOf(id, it) != null }) return true
            for (song in copies) {
                if (song.place.id !in stuck && isLeftover(track, missing, song) && (song.place !== place || track == null)) return true
                busy += song.place.id
            }
        }
        return earlier.any { it.id !in busy }
    }

    /** Where the file of the song has to be in the current place. */
    private fun pathsOf(track: Download): List<String> =
        track.paths.takeIf { place.isNamed && it.isNotEmpty() } ?: listOf(SongPlace.plain(track.youtubeId))

    /** The files of the track that are not in the current place. */
    fun missingPaths(track: Download): List<String> {
        val here = songs[track.youtubeId].orEmpty().filter { it.place === place }.map(Song::path).toSet()
        return pathsOf(track) - here
    }

    /** A file with tags is good for every folder that wants it under the same name. The app takes every AAC file. */
    private fun sourceOf(youtubeId: String, path: String): Song? = songs[youtubeId]?.find {
        when {
            '/' !in path -> it.path.endsWith(SongPlace.AUDIO)
            else -> '/' in it.path && it.path.substringAfterLast('/') == path.substringAfterLast('/')
        }
    }

    private fun isLeftover(track: Download?, missing: List<String>, song: Song): Boolean =
        track == null || (missing.isEmpty() && (song.place !== place || song.path !in pathsOf(track)))

    /** Copies what is here already, and deletes what nobody needs when the track is complete. */
    fun settle(track: Download) {
        for (path in missingPaths(track)) {
            val song = sourceOf(track.youtubeId, path) ?: continue
            write(track.youtubeId, path) { output -> song.place.read(song.path).use { it.copyTo(output) } }
        }
        clean(track.youtubeId, track)
    }

    @Synchronized
    private fun clean(youtubeId: String, track: Download?) {
        val missing = track?.let(::missingPaths).orEmpty()
        for (song in songs[youtubeId].orEmpty()) if (isLeftover(track, missing, song)) remove(youtubeId, song)
    }

    /** Deletes what no list wants any more. */
    @Synchronized
    fun clean() {
        val wanted = readWanted().associateBy(Download::youtubeId)
        for (id in songs.keys) clean(id, wanted[id])
    }

    private fun remove(youtubeId: String, song: Song) {
        song.place.delete(song.path)
        val left = songs[youtubeId].orEmpty() - song
        songs = if (left.isEmpty()) songs - youtubeId else songs + (youtubeId to left)
        name(song.place, song.path, null)
    }

    /** Copies, renames and empties the earlier places. [goOn] is asked before every song. */
    fun move(goOn: () -> Boolean, left: (SongPlace) -> Unit): Unit = synchronized(moving) {
        val target = place
        for (track in readWanted()) {
            if (track.youtubeId !in songs) continue
            if (!goOn() || place !== target) return
            try {
                settle(track)
            } catch (e: IOException) {
                if (isFull(e)) throw e
                // The card was taken out just now.
                if (target.list() == null) return rescan()
                synchronized(this) { stuck += track.youtubeId }
            }
        }
        clean()
        rescan()
        val used = songs.values.flatten().map { it.place.id }.toSet()
        for (old in places.drop(1)) {
            if (old.id !in reached || old.id in used) continue
            old.leave()
            drop(old)
            left(old)
        }
        // Not again and again.
        if (hasToMove()) synchronized(this) { stuck += places.map(SongPlace::id) }
    }

    /** False when [isWanted] says so at the end. */
    private fun write(youtubeId: String, path: String, isWanted: () -> Boolean = { true }, write: (OutputStream) -> Unit): Boolean {
        val target = place
        val part = target.begin(path)
        var done = false
        try {
            write(part.output)
            synchronized(this) {
                if (!isWanted()) return false
                // Whatever has the name now is another song, and the name is noted before the song has it.
                songs.entries.find { (id, copies) -> id != youtubeId && copies.any { it.place === target && it.path == path } }
                    ?.let { (id, copies) -> remove(id, copies.first { it.place === target && it.path == path }) }
                if (target.isNamed) name(target, path, youtubeId)
                val song = Song(target, path, part.finish())
                val others = songs[youtubeId].orEmpty().filterNot { it.place === target && it.path == path }
                songs = songs + (youtubeId to listOf(song) + others)
                done = true
            }
            return true
        } finally {
            if (!done) part.drop()
        }
    }

    private fun name(place: SongPlace, path: String, youtubeId: String?) {
        val own = named[place.id].orEmpty()
        if (own[path] == youtubeId) return
        named = named + (place.id to if (youtubeId == null) own - path else own + (path to youtubeId))
        replace(names, AppJson.encodeToString(NAMES, named))
    }

    private fun readNames(): Map<String, Map<String, String>> = try {
        if (names.exists()) AppJson.decodeFromString(NAMES, names.readText()) else emptyMap()
    } catch (_: IllegalArgumentException) {
        emptyMap()
    }

    fun has(youtubeId: String): Boolean = youtubeId in songs

    /** Size in bytes by YouTube id, of all its files. */
    fun stored(): Map<String, Long> = songs.mapValues { (_, copies) -> copies.sumOf(Song::size) }

    /** Address of the song for the player; with [onlyAac] only of a file that is AAC. */
    fun audio(youtubeId: String, onlyAac: Boolean = false): String? =
        songs[youtubeId].orEmpty().filter { !onlyAac || it.path.endsWith(SongPlace.AUDIO) }.firstNotNullOfOrNull {
            try {
                it.place.address(it.path)
            } catch (_: IOException) {
                null
            }
        }

    fun cover(coverId: String, size: Int): File? =
        if (valid(coverId)) File(covers, "${coverId}_$size.jpg").takeIf(File::exists) else null

    /** Lets [write] fill the file; false when the track was given up meanwhile. */
    fun saveAudio(youtubeId: String, path: String = SongPlace.plain(youtubeId), write: (OutputStream) -> Unit): Boolean {
        require(valid(youtubeId))
        return write(youtubeId, path, { readWanted().any { it.youtubeId == youtubeId } }, write)
    }

    fun saveCover(coverId: String, size: Int, write: (OutputStream) -> Unit) {
        require(valid(coverId))
        val part = File(covers, "${coverId}_$size.part")
        try {
            part.outputStream().use(write)
            part.renameTo(File(covers, "${coverId}_$size.jpg"))
        } finally {
            part.delete()
        }
    }

    @Synchronized
    fun delete(youtubeId: String) {
        for (song in songs[youtubeId].orEmpty()) remove(youtubeId, song)
    }

    /** Several tracks can show the same cover, so covers go only when none of them is left. */
    @Synchronized
    fun deleteCoversExcept(coverIds: Set<String>) {
        for (file in covers.listFiles().orEmpty()) {
            if (file.extension == "jpg" && file.name.substringBeforeLast('_') !in coverIds) file.delete()
        }
    }

    /** The choice of the place stays: it belongs to the device. */
    @Synchronized
    fun clear() {
        state.delete()
        wanted.delete()
        downloads = null
        rescan()
        songs.keys.forEach(::delete)
        covers.listFiles()?.forEach(File::delete)
    }

    @Synchronized
    fun readState(): String? = if (state.exists()) state.readText() else null

    @Synchronized
    fun writeState(json: String) = replace(state, json)

    @Synchronized
    fun readWanted(): List<Download> = downloads ?: try {
        if (wanted.exists()) AppJson.decodeFromString(ListSerializer(Download.serializer()), wanted.readText()) else emptyList()
    } catch (_: IllegalArgumentException) {
        emptyList()
    }.also { downloads = it }

    @Synchronized
    fun writeWanted(tracks: List<Download>) {
        val good = tracks.filter { valid(it.youtubeId) }
        replace(wanted, AppJson.encodeToString(ListSerializer(Download.serializer()), good))
        downloads = good
    }

    /** What still has to be loaded: the audio, or only the cover, which can change. */
    fun missing(): List<Download> {
        val here = covers.list().orEmpty().toSet()
        return readWanted().filterNot { missingPaths(it).isEmpty() && missingCovers(it, here).isEmpty() }
    }

    /** The sizes of its cover that are not here. */
    fun missingCovers(track: Download, here: Set<String> = covers.list().orEmpty().toSet()): List<Int> {
        val id = track.coverId?.takeIf(::valid) ?: return emptyList()
        return COVER_SIZES.filter { "${id}_$it.jpg" !in here }
    }

    private fun replace(file: File, text: String) {
        val part = File(root, file.name + ".part")
        part.writeText(text)
        if (!part.renameTo(file)) throw IOException("Could not write $file")
    }

    companion object {
        val COVER_SIZES = listOf(120, 600)
        private val NAMES = MapSerializer(String.serializer(), MapSerializer(String.serializer(), String.serializer()))
        private val ID = Regex("[A-Za-z0-9_-]{1,64}")

        /** Ids come from the server and become file names. */
        fun valid(youtubeId: String): Boolean = ID.matches(youtubeId)
    }
}
