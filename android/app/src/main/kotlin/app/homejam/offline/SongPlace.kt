package app.homejam.offline

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.storage.StorageManager
import android.provider.DocumentsContract
import android.provider.DocumentsContract.Document
import androidx.core.net.toUri
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.util.concurrent.ConcurrentHashMap

/** A song that is being written. Until [finish] nobody sees it. */
interface Part {
    val output: OutputStream

    /** Its size in bytes. */
    fun finish(): Long
    fun drop()
}

/**
 * Where songs lie: in the app as `{youtube_id}.m4a`, or in a folder the user chose under the names of [DownloadNames]. A path is
 * relative to the place and has one folder at most. Methods may throw an [IOException].
 */
interface SongPlace {
    val id: String

    /** Whether people look into it, so that its files need names and tags. */
    val isNamed: Boolean

    /** Size in bytes by path, or null when it cannot be reached: deleted, or on a card that is not there. */
    fun list(): Map<String, Long>?

    /** For the player. */
    fun address(path: String): String
    fun read(path: String): InputStream
    fun begin(path: String): Part

    /** Its folder goes too when nothing else is in it. */
    fun delete(path: String)

    /** Not used any more: an empty folder goes too. */
    fun leave()

    companion object {
        const val AUDIO = ".m4a"
        const val PART = ".part"

        /** Made inside of the folder the user picks, so everything in it is ours to delete. */
        const val FOLDER = "Homejam"

        /** The path of a song in the app. In a folder only downloads from before they had names are called that. */
        fun plain(youtubeId: String) = youtubeId + AUDIO
    }
}

class AppPlace(private val folder: File) : SongPlace {
    override val id = ID
    override val isNamed = false

    init {
        folder.mkdirs()
        for (file in folder.listFiles().orEmpty()) if (!file.name.endsWith(SongPlace.AUDIO)) file.delete()
    }

    private fun file(path: String) = File(folder, path)

    override fun list(): Map<String, Long>? =
        folder.listFiles()?.filter { it.name.endsWith(SongPlace.AUDIO) }?.associate { it.name to it.length() }

    override fun address(path: String): String = file(path).toURI().toString()

    override fun read(path: String): InputStream = file(path).inputStream()

    override fun begin(path: String): Part {
        val part = file(path + SongPlace.PART)
        return object : Part {
            override val output = part.outputStream()

            override fun finish(): Long {
                output.close()
                val target = file(path)
                if (!part.renameTo(target)) throw IOException("Could not rename $part")
                return target.length()
            }

            override fun drop() {
                output.close()
                part.delete()
            }
        }
    }

    override fun delete(path: String) {
        file(path).delete()
    }

    override fun leave() = Unit

    companion object {
        const val ID = "app"
    }
}

/** A folder from the system's picker, also on a card or a stick. [id] is its address, with the permission in it. */
class FolderPlace(private val context: Context, override val id: String) : SongPlace {
    private val resolver = context.contentResolver
    private val folder = id.toUri()

    /** What the user picked; the folder lies in it. */
    val picked: Uri = DocumentsContract.buildTreeDocumentUri(folder.authority, DocumentsContract.getTreeDocumentId(folder))

    override val isNamed = true

    /** Ids of the documents by path, folders too. The system knows files only by them. */
    private val documents = ConcurrentHashMap<String, String>()

    /** What the providers of the system throw instead of an [IOException]. */
    private inline fun <T> io(run: () -> T): T = try {
        run()
    } catch (e: RuntimeException) {
        throw IOException(e)
    }

    private fun document(path: String): Uri =
        DocumentsContract.buildDocumentUriUsingTree(folder, documents[path] ?: throw FileNotFoundException(path))

    override fun list(): Map<String, Long>? = try {
        io {
            // A missing folder has no children either, so it is asked for first.
            val there = resolver.query(folder, arrayOf(Document.COLUMN_DOCUMENT_ID), null, null, null)?.use { it.moveToFirst() } == true
            if (there) files() else null
        }
    } catch (_: IOException) {
        null
    }

    private fun files(): Map<String, Long>? {
        val sizes = mutableMapOf<String, Long>()
        val found = mutableMapOf<String, String>()
        val folders = mutableMapOf<String, String>()
        look("", DocumentsContract.getDocumentId(folder), found, sizes, folders) ?: return null
        for ((name, document) in folders) look("$name/", document, found, sizes, null) ?: return null
        found += folders
        documents.keys.retainAll(found.keys)
        documents.putAll(found)
        return sizes
    }

    /** Null when the provider does not answer. */
    private fun look(
        prefix: String, parent: String, found: MutableMap<String, String>, sizes: MutableMap<String, Long>, folders: MutableMap<String, String>?,
    ): Unit? {
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(folder, parent)
        val columns = arrayOf(Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_SIZE, Document.COLUMN_MIME_TYPE)
        return resolver.query(children, columns, null, null, null)?.use { rows ->
            while (rows.moveToNext()) {
                val name = rows.getString(1) ?: continue
                if (rows.getString(3) == Document.MIME_TYPE_DIR) {
                    folders?.put(name, rows.getString(0))
                } else {
                    found[prefix + name] = rows.getString(0)
                    if (!name.endsWith(SongPlace.PART)) sizes[prefix + name] = rows.getLong(2)
                }
            }
        }
    }

    override fun address(path: String): String = document(path).toString()

    override fun read(path: String): InputStream = io {
        resolver.openInputStream(document(path)) ?: throw FileNotFoundException(path)
    }

    /** The folder a path lies in, made when it is not there. */
    private fun parent(path: String): Uri {
        val name = path.substringBeforeLast('/', "")
        if (name.isEmpty()) return folder
        if (!documents.containsKey(name)) {
            val made = DocumentsContract.createDocument(resolver, folder, Document.MIME_TYPE_DIR, name) ?: throw IOException("No folder $name")
            documents[name] = DocumentsContract.getDocumentId(made)
        }
        return document(name)
    }

    /** [Part.finish] and [Part.drop] close the stream. */
    @SuppressLint("Recycle")
    override fun begin(path: String): Part = io {
        remove(path + SongPlace.PART)
        // Any other type would make the system add an ending of its own.
        val name = path.substringAfterLast('/') + SongPlace.PART
        val part = DocumentsContract.createDocument(resolver, parent(path), "application/octet-stream", name) ?: throw IOException("No file for $name")
        object : Part {
            override val output = resolver.openOutputStream(part) ?: throw IOException("Could not open $part")

            override fun finish(): Long = io {
                output.close()
                remove(path)
                val song = DocumentsContract.renameDocument(resolver, part, path.substringAfterLast('/')) ?: throw IOException("Could not rename $part")
                documents[path] = DocumentsContract.getDocumentId(song)
                resolver.openFileDescriptor(song, "r")?.use { it.statSize } ?: 0
            }

            override fun drop() {
                try {
                    output.close()
                    io { DocumentsContract.deleteDocument(resolver, part) }
                    removeEmpty(path.substringBeforeLast('/', ""))
                } catch (_: IOException) {
                    // The card is gone.
                }
            }
        }
    }

    override fun delete(path: String) {
        remove(path)
        removeEmpty(path.substringBeforeLast('/', ""))
    }

    private fun remove(path: String) {
        if (!documents.containsKey(path)) return
        try {
            io { DocumentsContract.deleteDocument(resolver, document(path)) }
        } catch (_: IOException) {
            // Somebody else deleted it, or the card is gone: then it is found again.
        }
        documents.remove(path)
    }

    private fun removeEmpty(name: String) {
        if (name.isEmpty() || documents.keys.any { it.startsWith("$name/") }) return
        try {
            if (io { isEmpty(document(name)) }) remove(name)
        } catch (_: IOException) {
            // As above.
        }
    }

    /** Deleting a folder takes along whatever is in it. */
    private fun isEmpty(folder: Uri): Boolean {
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(folder, DocumentsContract.getDocumentId(folder))
        return resolver.query(children, arrayOf(Document.COLUMN_DOCUMENT_ID), null, null, null)?.use { it.count == 0 } == true
    }

    override fun leave() {
        try {
            io { if (isEmpty(folder)) DocumentsContract.deleteDocument(resolver, folder) }
        } catch (_: IOException) {
            // Not ours any more.
        }
    }

    /** "SD card: Music/Homejam". */
    fun name(): String {
        val path = DocumentsContract.getDocumentId(folder)
        val volume = path.substringBefore(':', "")
        val shown = path.substringAfter(':')
        if (folder.authority != DEVICE_FILES || volume == "primary") return shown
        val storage = context.getSystemService(StorageManager::class.java).storageVolumes.find { it.uuid == volume }
        return "${storage?.getDescription(context) ?: volume}: $shown"
    }

    companion object {
        private const val ACCESS = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        private const val DEVICE_FILES = "com.android.externalstorage.documents"

        /** A new folder of our own in what the user picked: another app or another installation may use the one that is there. */
        fun create(context: Context, picked: Uri): FolderPlace = try {
            context.contentResolver.takePersistableUriPermission(picked, ACCESS)
            val parent = DocumentsContract.buildDocumentUriUsingTree(picked, DocumentsContract.getTreeDocumentId(picked))
            val made = DocumentsContract.createDocument(context.contentResolver, parent, Document.MIME_TYPE_DIR, SongPlace.FOLDER)
            FolderPlace(context, (made ?: throw IOException("No folder in $picked")).toString())
        } catch (e: RuntimeException) {
            throw IOException(e)
        }

        fun release(context: Context, picked: Uri) = try {
            context.contentResolver.releasePersistableUriPermission(picked, ACCESS)
        } catch (_: SecurityException) {
            // Given back already.
        }
    }
}
