package app.homejam

import android.system.ErrnoException
import android.system.OsConstants
import app.homejam.net.Album
import app.homejam.net.ApiJson
import app.homejam.net.ArtistRef
import app.homejam.net.SourceAudio
import app.homejam.offline.AppPlace
import app.homejam.offline.Download
import app.homejam.offline.DownloadNames
import app.homejam.offline.FolderNames
import app.homejam.offline.OfflineFiles
import app.homejam.offline.OfflineSource
import app.homejam.offline.Part
import app.homejam.offline.SongFormat
import app.homejam.offline.SongPlace
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.net.URI

class OfflineFilesTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val files by lazy { OfflineFiles(folder.root) }
    private fun OutputStream.text(text: String) = write(text.toByteArray())
    private fun OfflineFiles.text(youtubeId: String) = audio(youtubeId)?.let { File(URI(it)).readText() }
    private val one = Download(1, "vid00000001", "cover000001")
    private val two = Download(2, "vid00000002")

    @Test
    fun `keeps complete files and finds them again`() {
        files.writeWanted(listOf(one, two))
        assertTrue(files.saveAudio(one.youtubeId) { it.text("music") })
        assertEquals(mapOf(one.youtubeId to 5L), files.stored())
        // Its cover is still missing.
        assertEquals(listOf(one, two), files.missing())
        assertEquals(listOf(120, 600), files.missingCovers(one))
        for (size in OfflineFiles.COVER_SIZES) files.saveCover("cover000001", size) { it.text("cover") }
        assertEquals(listOf(two), files.missing())
        assertEquals("music", OfflineFiles(folder.root).text(one.youtubeId))
    }

    @Test
    fun `leaves nothing of a broken download`() {
        files.writeWanted(listOf(one))
        assertThrows(IOException::class.java) {
            files.saveAudio(one.youtubeId) {
                it.text("mu")
                throw IOException("connection lost")
            }
        }
        assertFalse(files.has(one.youtubeId))
        assertEquals(0, File(folder.root, "audio").list()?.size)
    }

    @Test
    fun `drops a track that was given up while it was loading`() {
        files.writeWanted(listOf(one))
        val kept = files.saveAudio(one.youtubeId) {
            it.text("music")
            files.writeWanted(emptyList())
        }
        assertFalse(kept)
        assertFalse(files.has(one.youtubeId))
    }

    @Test
    fun `deletes tracks, covers that nobody needs and everything`() {
        files.writeWanted(listOf(one, two))
        files.writeState("{}")
        for (track in listOf(one, two)) files.saveAudio(track.youtubeId) { it.text("music") }
        for (id in listOf("cover000001", "_old_cover_")) files.saveCover(id, 120) { it.text("cover") }
        files.delete(one.youtubeId)
        assertNull(files.audio(one.youtubeId))
        // Another track may show the same one.
        files.deleteCoversExcept(setOf("cover000001"))
        assertEquals("cover", files.cover("cover000001", 120)?.readText())
        assertNull(files.cover("_old_cover_", 120))
        files.clear()
        assertNull(files.readState())
        assertTrue(files.stored().isEmpty())
        assertTrue(files.readWanted().isEmpty())
    }

    @Test
    fun `accepts no paths as ids`() {
        files.writeWanted(listOf(Download(1, "../../settings"), one))
        assertEquals(listOf(one), files.readWanted())
        assertNull(files.cover("../state", 120))
        assertThrows(IllegalArgumentException::class.java) { files.saveAudio("../x") {} }
    }

    /** A folder on a memory card. */
    private inner class Card(private val name: String) : SongPlace by AppPlace(File(folder.root, name)) {
        private val place = AppPlace(File(folder.root, name))
        override val id = name
        var inserted = true
        var broken: String? = null
        var full = false
        var left = false

        override fun list() = if (inserted) place.list() else null

        override fun begin(path: String) = if (full) throw IOException(ErrnoException("write", OsConstants.ENOSPC)) else place.begin(path)

        override fun read(path: String) = if (path == broken?.let(SongPlace::plain)) throw IOException("bad block") else place.read(path)

        override fun leave() {
            left = true
        }
    }

    private fun Set<String>.ids() = map { it.removeSuffix(SongPlace.AUDIO) }.toSet()

    private fun fill() {
        files.writeWanted(listOf(one, two))
        for (track in listOf(one, two)) files.saveAudio(track.youtubeId) { it.text(track.youtubeId) }
    }

    @Test
    fun `moves the songs to another place and back`() {
        fill()
        val card = Card("card")
        files.use(card)
        assertTrue(files.hasToMove())
        assertEquals(one.youtubeId, files.text(one.youtubeId))
        files.move({ true }, {})
        assertFalse(files.hasToMove())
        assertEquals(setOf(one.youtubeId, two.youtubeId), card.list()?.keys?.ids())
        assertEquals(0, File(folder.root, "audio").list()?.size)
        assertEquals(two.youtubeId, files.text(two.youtubeId))

        files.useApp()
        files.move({ true }, {})
        assertTrue(card.left)
        assertEquals(listOf(AppPlace.ID), files.placeIds())
        assertEquals(one.youtubeId, files.text(one.youtubeId))
        assertEquals(2, File(folder.root, "audio").list()?.size)
    }

    @Test
    fun `goes on with a move after a restart`() {
        fill()
        var remembered = emptyList<String>()
        val card = Card("card")
        val before = OfflineFiles(folder.root, listOf(AppPlace(File(folder.root, "audio")))) { remembered = it }
        before.use(card)
        var songs = 0
        before.move({ songs++ == 0 }, {})
        assertEquals(1, card.list()?.size)
        assertEquals(listOf("card", AppPlace.ID), remembered)

        val after = OfflineFiles(folder.root, listOf(card, AppPlace(File(folder.root, "audio"))))
        assertEquals(2, after.stored().size)
        assertTrue(after.hasToMove())
        after.move({ true }, {})
        assertEquals(2, card.list()?.size)
        assertEquals(listOf("card"), after.placeIds())
    }

    @Test
    fun `keeps the songs when the new place is full`() {
        fill()
        val card = Card("card").apply { full = true }
        files.use(card)
        assertThrows(IOException::class.java) { files.move({ true }, {}) }
        assertEquals(2, files.stored().size)
        assertEquals(one.youtubeId, files.text(one.youtubeId))
    }

    @Test
    fun `leaves a song that cannot be read where it is`() {
        val card = Card("card")
        files.use(card)
        fill()
        card.broken = one.youtubeId
        files.useApp()
        files.move({ true }, {})
        assertEquals(setOf(one.youtubeId), card.list()?.keys?.ids())
        assertFalse(card.left)
        // Not again and again.
        assertFalse(files.hasToMove())
        assertEquals(2, files.stored().size)
    }

    @Test
    fun `waits for a card that is gone`() {
        val card = Card("card")
        files.use(card)
        fill()
        card.inserted = false
        files.rescan()
        assertFalse(files.reachable)
        assertFalse(files.has(one.youtubeId))
        files.writeWanted(listOf(two))
        card.inserted = true
        files.rescan()
        assertTrue(files.reachable)
        assertEquals(setOf(one.youtubeId, two.youtubeId), files.stored().keys)
    }

    /** A folder the user looks into. */
    private inner class Folder(private val name: String) : SongPlace {
        private val root = File(folder.root, name)
        override val id = name
        override val isNamed = true

        override fun list(): Map<String, Long>? =
            root.walk().filter(File::isFile).associate { it.relativeTo(root).path to it.length() }

        override fun address(path: String) = File(root, path).toURI().toString()
        override fun read(path: String) = File(root, path).inputStream()
        override fun begin(path: String): Part {
            val file = File(root, "$path.part").apply { parentFile?.mkdirs() }
            return object : Part {
                override val output = file.outputStream()
                override fun finish(): Long {
                    file.renameTo(File(root, path))
                    return File(root, path).length()
                }

                override fun drop() {
                    file.delete()
                }
            }
        }

        override fun delete(path: String) {
            File(root, path).delete()
        }

        override fun leave() {
            root.deleteRecursively()
        }

        fun names() = list().orEmpty().keys
    }

    private fun load(files: OfflineFiles, vararg wanted: Download) {
        files.writeWanted(wanted.toList())
        for (track in files.readWanted()) {
            files.settle(track)
            while (true) {
                val path = files.missingPaths(track).firstOrNull() ?: break
                loaded += path
                files.saveAudio(track.youtubeId, path) { it.text(track.youtubeId) }
                files.settle(track)
            }
        }
        files.clean()
    }

    private val loaded = mutableListOf<String>()

    @Test
    fun `has names in a folder of the user, and loads a song once`() {
        val stick = Folder("stick")
        files.use(stick)
        load(files, one.copy(paths = listOf("Party/A - One.m4a", "Chill/A - One.m4a")), two.copy(paths = listOf("Party/A - Two.m4a")))
        assertEquals(setOf("Party/A - One.m4a", "Chill/A - One.m4a", "Party/A - Two.m4a"), stick.names())
        assertEquals(listOf("Party/A - One.m4a", "Party/A - Two.m4a"), loaded)
        assertEquals(22L, files.stored()[one.youtubeId])

        // It still knows after a restart which song is which.
        val again = OfflineFiles(folder.root, listOf(stick))
        assertEquals(one.youtubeId, again.text(one.youtubeId))
        assertFalse(again.hasToMove())

        // The playlist got another name, the other one is gone.
        again.writeWanted(listOf(one.copy(paths = listOf("Party 2/A - One.m4a"))))
        again.clean()
        assertTrue(again.hasToMove())
        assertEquals(one.youtubeId, again.text(one.youtubeId))
        again.move({ true }, {})
        assertFalse(again.hasToMove())
        assertEquals(setOf("Party 2/A - One.m4a"), stick.names())
        assertEquals(2, loaded.size)
    }

    @Test
    fun `gets songs from the app again with tags, and brings them back without the server`() {
        fill()
        val stick = Folder("stick")
        files.use(stick)
        val named = arrayOf(one.copy(paths = listOf("Party/A - One.m4a")), two.copy(paths = listOf("Party/A - Two.mp3")))
        files.writeWanted(named.toList())
        assertFalse(files.hasToMove())
        assertEquals(one.youtubeId, files.text(one.youtubeId))
        load(files, *named)
        assertEquals(0, File(folder.root, "audio").list()?.size)
        assertTrue(files.hasToMove())
        files.move({ true }, {})
        assertEquals(listOf("stick"), files.placeIds())

        // The app only takes AAC.
        files.useApp()
        assertTrue(files.hasToMove())
        files.move({ true }, {})
        assertEquals(listOf(SongPlace.plain(one.youtubeId)), File(folder.root, "audio").list()?.toList())
        assertEquals(listOf(two.youtubeId), files.missing().map(Download::youtubeId) - one.youtubeId)
        assertEquals(two.youtubeId, files.text(two.youtubeId))
        assertNull(files.audio(two.youtubeId, onlyAac = true))
        assertFalse(files.hasToMove())
    }

    @Test
    fun `replaces the files from before they had names, and another song of the same name`() {
        val stick = Folder("stick")
        stick.begin(SongPlace.plain(one.youtubeId)).apply { output.text("old") }.finish()
        files.use(stick)
        assertEquals("old", files.text(one.youtubeId))
        // An older server makes no files with tags.
        load(files, one)
        assertEquals(emptyList<String>(), loaded)
        load(files, one.copy(paths = listOf("Party/A - One.m4a")))
        assertEquals(setOf("Party/A - One.m4a"), stick.names())
        load(files, two.copy(paths = listOf("Party/A - One.m4a")))
        assertEquals(two.youtubeId, files.text(two.youtubeId))
        assertFalse(files.has(one.youtubeId))
    }

    @Serializable
    private class Names(val why: String, val format: String, val sources: List<Source>, val files: Map<String, Long>)

    @Serializable
    private class Source(val key: String, val name: String, val artist: String? = null, val tracks: List<JsonArray>)

    @Test
    fun `names follow the shared cases`() {
        for (case in ApiJson.decodeFromString<List<Names>>(shared("download-names.json"))) {
            val sources = case.sources.map { source ->
                val tracks = source.tracks.map { (id, title, artist, flac) ->
                    val audio = SourceAudio("x", sizeBytes = 0, lossless = false, flac = flac.jsonPrimitive.boolean)
                    track(id.jsonPrimitive.long).copy(
                        title = title.jsonPrimitive.content, artist = ArtistRef(1, artist.jsonPrimitive.content), sourceAudio = audio,
                    )
                }
                val album = source.artist?.let { Album(1, source.name, artist = ArtistRef(1, it)) }
                OfflineSource(source.key, source.name, tracks, album = album)
            }
            val paths = DownloadNames.paths(sources, SongFormat.valueOf(case.format.uppercase()), FolderNames("Liked", "Singles"))
            assertEquals(case.why, case.files, paths.mapValues { it.value.id })
        }
    }
}
