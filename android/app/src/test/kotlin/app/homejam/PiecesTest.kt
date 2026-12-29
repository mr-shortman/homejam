package app.homejam

import app.homejam.player.PieceDataSource
import app.homejam.player.Pieces
import java.io.EOFException
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class PiecesTest {
    private val song = ByteArray(1000) { it.toByte() }

    private inner class FakeServer(val knowsRanges: Boolean = true, val breaksAt: Int = 1000) : Pieces.Server {
        val asked = mutableListOf<String>()
        private var position = 0
        private var end = 0
        private var isOpen = false

        override fun open(offset: Long, length: Long?): Long {
            check(!isOpen)
            isOpen = true
            asked += "$offset+${length ?: "all"}"
            position = offset.toInt()
            end = if (length == null) 1000 else minOf(1000, position + length.toInt())
            return length ?: (1000 - offset)
        }

        override fun available() = 1000L.takeIf { knowsRanges }

        override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
            check(isOpen)
            val count = minOf(length, minOf(end, breaksAt) - position)
            if (count <= 0) return Pieces.END
            song.copyInto(buffer, offset, position, position + count)
            position += count
            return count
        }

        override fun close() {
            isOpen = false
        }
    }

    private fun Pieces.readAll(): ByteArray {
        var all = ByteArray(0)
        val buffer = ByteArray(128)
        while (true) {
            val count = read(buffer, 0, buffer.size)
            if (count == Pieces.END) return all
            all += buffer.copyOf(count)
        }
    }

    @Test
    fun `a song comes in pieces and is complete`() {
        val server = FakeServer()
        val pieces = Pieces(server, 300)
        assertEquals(1000, pieces.open(null))
        assertArrayEquals(song, pieces.readAll())
        assertEquals(listOf("0+300", "300+300", "600+300", "900+100"), server.asked)
    }

    @Test
    fun `the next piece is asked for only when it is read`() {
        val server = FakeServer()
        val pieces = Pieces(server, 300)
        pieces.open(null)
        assertEquals(300, pieces.read(ByteArray(400), 0, 400))
        assertEquals(listOf("0+300"), server.asked)
    }

    @Test
    fun `only as much as wanted`() {
        val server = FakeServer()
        val pieces = Pieces(server, 300)
        assertEquals(400, pieces.open(400))
        assertArrayEquals(song.copyOf(400), pieces.readAll())
        server.close()
        assertEquals(50, pieces.open(50))
        assertArrayEquals(song.copyOf(50), pieces.readAll())
        assertEquals(listOf("0+300", "300+100", "0+50"), server.asked)
    }

    @Test
    fun `without ranges it is one answer`() {
        val server = FakeServer(knowsRanges = false)
        val pieces = Pieces(server, 300)
        assertEquals(1000, pieces.open(null))
        assertArrayEquals(song, pieces.readAll())
        assertEquals(listOf("0+300", "0+all"), server.asked)
    }

    @Test
    fun `an answer that breaks off is an error and not the end`() {
        val pieces = Pieces(FakeServer(breaksAt = 450), 300)
        pieces.open(null)
        assertThrows(EOFException::class.java) { pieces.readAll() }
    }

    @Test
    fun `size of the file`() {
        assertEquals(5783978L, PieceDataSource.sizeOf(mapOf("content-range" to listOf("bytes 0-99/5783978"))))
        assertNull(PieceDataSource.sizeOf(mapOf("Content-Range" to listOf("bytes */5783978"))))
        assertNull(PieceDataSource.sizeOf(mapOf("Content-Range" to listOf("bytes 0-99/*"))))
        assertNull(PieceDataSource.sizeOf(emptyMap()))
    }
}
