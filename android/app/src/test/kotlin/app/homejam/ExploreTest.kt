package app.homejam

import app.homejam.net.ApiJson
import app.homejam.net.Explore
import app.homejam.net.HomeData
import app.homejam.net.InstantSong
import app.homejam.net.NextSong
import app.homejam.net.YtMusicTrack
import kotlinx.serialization.encodeToString
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ExploreTest {
    private fun song(number: Int, id: String? = "video$number") = YtMusicTrack(id, "Song $number", listOf("Band"), "Record", 200)

    private val songs = listOf(song(1), song(2), song(3, id = null), song(4), song(5))

    private fun after(index: Int, shuffle: Boolean) = NextSong.after(index, songs, shuffle).map { it.title }

    @Test
    fun `the rest of the list follows, without what is not available`() {
        assertEquals(listOf("Song 4", "Song 5"), after(1, shuffle = false))
        assertEquals(emptyList<String>(), after(4, shuffle = false))
    }

    @Test
    fun `with the shuffle all others follow`() {
        assertEquals(listOf("Song 1", "Song 4", "Song 5"), after(1, shuffle = true))
    }

    @Test
    fun `the server takes only so many`() {
        val many = List(300) { song(it) }
        assertEquals(200, NextSong.after(0, many, shuffle = false).size)
    }

    @Test
    fun `the request has the names of the server`() {
        assertNull(InstantSong.of(songs[2]))
        val body = ApiJson.encodeToString(InstantSong.of(songs[0])!!.copy(then = NextSong.after(3, songs, shuffle = false)))
        assertTrue(body, """"then":[{"youtube_id":"video5","title":"Song 5","artists":["Band"],"album":"Record","duration_s":200}]""" in body)
    }

    @Test
    fun `a page that is not there yet`() {
        val page = ApiJson.decodeFromString<Explore>("""{"loading":true,"problem":null,"songs":[],"artists":[],"releases":[]}""")
        assertTrue(page.loading)
        // Without the field the server is older, and the card would lead nowhere.
        assertNull(ApiJson.decodeFromString<HomeData>("{}").exploreCovers)
    }
}
