package app.homejam.player

import android.net.Uri
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.DataSpec
import androidx.media3.datasource.TransferListener
import java.io.EOFException
import kotlin.math.min

/**
 * Asks for something piece by piece. The player stops reading when it has enough, but an answer that is on its way comes in
 * anyway: with HTTP/2 up to 16 MB, so the beginning of a song would cost the data of all of it.
 */
@OptIn(UnstableApi::class)
class Pieces(private val server: Server, private val pieceBytes: Long) {
    interface Server {
        /** From [offset] on; [length] is null for everything. Returns what the answer holds, or [UNKNOWN]. */
        fun open(offset: Long, length: Long?): Long

        /** How much there is from offset 0 on, when the answer was a part of it. */
        fun available(): Long?
        fun read(buffer: ByteArray, offset: Int, length: Int): Int
        fun close()
    }

    private var done = 0L
    private var length = 0L

    /** What is left of the piece that is open. */
    private var left = 0L

    fun open(wanted: Long?): Long {
        done = 0
        val available = if (wanted != null && wanted <= pieceBytes) {
            null
        } else {
            server.open(0, pieceBytes)
            // Null: something on the way does not know ranges.
            server.available().also { if (it == null) server.close() }
        }
        if (available == null) {
            length = server.open(0, wanted)
            left = length
        } else {
            length = min(wanted ?: available, available)
            left = min(pieceBytes, length)
        }
        return length
    }

    fun read(buffer: ByteArray, offset: Int, count: Int): Int {
        if (count == 0) return 0
        if (length == UNKNOWN) return server.read(buffer, offset, count)
        if (done >= length) return END
        if (left == 0L) {
            server.close()
            val next = min(pieceBytes, length - done)
            server.open(done, next)
            left = next
        }
        val read = server.read(buffer, offset, min(count.toLong(), left).toInt())
        if (read == END) throw EOFException("Ended after $done of $length bytes")
        done += read
        left -= read
        return read
    }

    companion object {
        const val UNKNOWN = C.LENGTH_UNSET.toLong()
        const val END = C.RESULT_END_OF_INPUT
    }
}

/** A song of the server in [Pieces]. */
@OptIn(UnstableApi::class)
class PieceDataSource private constructor(private val server: DataSource) : DataSource {
    private var spec: DataSpec? = null

    private val pieces = Pieces(
        object : Pieces.Server {
            override fun open(offset: Long, length: Long?): Long =
                server.open(checkNotNull(spec).subrange(offset, length ?: C.LENGTH_UNSET.toLong()))

            override fun available(): Long? =
                sizeOf(server.responseHeaders)?.let { it - checkNotNull(spec).position }

            override fun read(buffer: ByteArray, offset: Int, length: Int): Int = server.read(buffer, offset, length)

            override fun close() = server.close()
        },
        PIECE_BYTES,
    )

    override fun open(dataSpec: DataSpec): Long {
        spec = dataSpec
        return pieces.open(dataSpec.length.takeIf { it != C.LENGTH_UNSET.toLong() })
    }

    override fun read(buffer: ByteArray, offset: Int, length: Int): Int = pieces.read(buffer, offset, length)

    override fun getUri(): Uri? = server.uri

    override fun getResponseHeaders(): Map<String, List<String>> = server.responseHeaders

    override fun addTransferListener(transferListener: TransferListener) = server.addTransferListener(transferListener)

    override fun close() = server.close()

    companion object {
        /** Also how often the player asks itself whether it has enough. About nine seconds of a usual song. */
        const val PIECE_BYTES = 256L * 1024

        fun over(server: DataSource.Factory) = DataSource.Factory { PieceDataSource(server.createDataSource()) }

        /** The size of the whole file in `Content-Range: bytes 0-99/1000`. */
        fun sizeOf(headers: Map<String, List<String>>): Long? =
            headers.entries.firstOrNull { it.key.equals("Content-Range", ignoreCase = true) }
                ?.value?.firstOrNull()?.takeIf { it.startsWith("bytes ") && !it.startsWith("bytes *") }
                ?.substringAfterLast('/')?.toLongOrNull()
    }
}
