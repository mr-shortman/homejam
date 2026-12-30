package app.homejam.net

import java.io.IOException
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.Request
import okhttp3.Response

/**
 * Songs may come directly from a node with a faster line than the server (`node_music.py`). The server is asked with
 * `direct=1` and answers with the way there, or with the song itself. When the way does not work, the song comes from the
 * server: players and downloads notice nothing of all this. [prefer] is what this device wants first. The same as `player/direct.ts`.
 */
class DirectSongs(
    private val origin: () -> String?,
    private val available: () -> Boolean,
    private val prefer: () -> String? = { null },
    private val now: () -> Long = System::currentTimeMillis,
) : Interceptor {
    private val failed: MutableSet<String> = Collections.synchronizedSet(HashSet())

    private class Way(val url: HttpUrl, val until: Long)

    /** The player asks for a song in many pieces, and all of them come the same way. By the address on the server. */
    private val ways = ConcurrentHashMap<HttpUrl, Way>()

    @Volatile private var inARow = 0

    @Volatile private var restsUntil = 0L

    @Volatile private var wish: String? = null

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val song = request.url.queryParameter("v")
        val wanted = prefer()
        if (wanted != wish) {
            // Another wish, another chance.
            wish = wanted
            ways.clear()
            failed.clear()
            inARow = 0
            restsUntil = 0
        }
        if (song == null || !available() || !isStream(request.url) || song in failed || now() < restsUntil) {
            return chain.proceed(request)
        }
        var target = ways[request.url]?.takeIf { now() < it.until }?.url
        if (target == null) {
            val address = request.url.newBuilder().addQueryParameter("direct", "1")
            if (wanted != null) address.addQueryParameter("prefer", wanted)
            val asked = request.newBuilder().url(address.build()).build()
            val answer = chain.proceed(asked)
            if (answer.code != REDIRECT) return answer
            target = answer.header("Location")?.toHttpUrlOrNull()
            answer.close()
        }
        if (target != null && (target.isHttps || !request.url.isHttps)) {
            try {
                val sent = chain.withConnectTimeout(CONNECT_S, TimeUnit.SECONDS).proceed(songRequest(request, target))
                if (sent.isSuccessful) {
                    inARow = 0
                    remember(request.url, target)
                    return sent
                }
                sent.close()
            } catch (error: IOException) {
                if (chain.call().isCanceled()) throw error
            }
        }
        ways.remove(request.url)
        hasFailed(song)
        return chain.proceed(request)
    }

    private fun remember(song: HttpUrl, target: HttpUrl) {
        if (ways[song]?.url == target) return
        ways.values.removeAll { now() >= it.until }
        ways[song] = Way(target, now() + KEPT_MS)
    }

    private fun isStream(url: HttpUrl): Boolean =
        originOf(url.toString()) == origin() && url.encodedPath.startsWith("/api/tracks/") &&
            url.pathSegments.last().let { it == "stream" || it == "stream.flac" }

    /** Only which part of the song is wanted: nothing that says who asks. */
    private fun songRequest(request: Request, target: HttpUrl): Request = Request.Builder().url(target).apply {
        for (name in listOf("Range", "Accept-Encoding")) request.header(name)?.let { header(name, it) }
    }.build()

    private fun hasFailed(song: String) {
        failed += song
        inARow += 1
        if (inARow < FAILURES) return
        // Something is in the way, for example a company network.
        restsUntil = now() + REST_MS
        inARow = 0
        failed.clear()
    }

    private companion object {
        const val REDIRECT = 307
        const val CONNECT_S = 5
        const val FAILURES = 3
        const val REST_MS = 10 * 60_000L

        /** The address works for at least six hours. */
        const val KEPT_MS = 60 * 60_000L
    }
}
