package app.homejam.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.homejam.R
import app.homejam.errorText
import app.homejam.net.ApiException
import app.homejam.net.Explore
import app.homejam.net.ExploreList
import app.homejam.net.Mix
import app.homejam.net.MixRef
import app.homejam.net.Mood
import app.homejam.net.MoodGroup
import app.homejam.net.MoodPage
import app.homejam.net.NewArtist
import app.homejam.net.NewRelease
import app.homejam.net.YtMusicTrack
import app.homejam.net.escaped
import app.homejam.net.youtubeUrl
import app.homejam.player.PlayerRole
import kotlinx.coroutines.delay
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** So many songs stand there before the user asks for the others. */
private const val SONGS_SHOWN = 10

/** The server says when the page is there; in case that gets lost. */
private const val ASK_AGAIN_MS = 5000L

/** The languages of the server; it has the names of the moods from YouTube Music. */
@Composable
private fun language(): String = if (LocalConfiguration.current.locales[0].language == "de") "de" else "en"

/** On the home page: the way to the explore page. */
@Composable
fun ExploreCard(covers: List<String>) {
    val ui = LocalUi.current
    Row(
        Modifier.padding(start = 16.dp, end = 16.dp, top = 24.dp).fillMaxWidth().clip(Shapes.large).hero()
            .tap { ui.open(Route.Explore) }.heightIn(min = 104.dp).padding(16.dp),
        Arrangement.spacedBy(14.dp),
        Alignment.CenterVertically,
    ) {
        Box(Modifier.size(46.dp).ground(Role.ACCENT, Shapes.round), Alignment.Center) { Glyph(Icons.Compass, Role.ON_ACCENT) }
        Column(Modifier.weight(1f), Arrangement.spacedBy(2.dp)) {
            Heading(text(R.string.explore))
            Label(text(R.string.explore_note), style = Type.second)
        }
        covers.firstOrNull()?.let { Remote(it, Modifier.size(64.dp), Shapes.card) }
        Glyph(Icons.ChevronRight, Role.MUTED)
    }
}

/** Mixes made for the user, and what is not in the library yet. A tap plays it, the plus keeps it. */
@Composable
fun ExplorePage() = Loaded<Explore>("/api/explore", "library", "radio") { today ->
    val account = LocalAccount.current
    val language = language()
    val moods = rememberAnswer<List<MoodGroup>>("/api/explore/moods?language=$language")
    var all by rememberSaveable { mutableStateOf(false) }
    if (today.loading || today.listsLoading) {
        LaunchedEffect(today) {
            while (true) {
                delay(ASK_AGAIN_MS)
                account.live.bump("radio")
            }
        }
    }
    ListPage(text(R.string.explore), plain = true) {
        if (today.loading) {
            item("busy") {
                Row(Modifier.padding(16.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                    Spinner()
                    Label(text(R.string.explore_searching), role = Role.MUTED)
                }
            }
        } else if (today.problem != null) {
            item("problem") { Trouble(ApiException(503, today.problem)) }
        } else if (today.songs.isEmpty()) {
            item("nothing") { Label(text(R.string.explore_nothing), Modifier.padding(16.dp), role = Role.MUTED) }
        }
        shelf("lists", { text(R.string.explore_lists) }, today.lists, { it.id.toString() }) { _, list -> ListTile(list) }
        if (today.listsLoading) {
            item("mixing") {
                Row(Modifier.padding(16.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                    Spinner()
                    Label(text(R.string.explore_mixing), role = Role.MUTED)
                }
            }
        }
        if (today.songs.isNotEmpty()) {
            item("songs-title") {
                PartTitle(text(R.string.explore_songs)) { PlayListButton(today.songs, Modifier.padding(end = 8.dp)) }
                Label(text(R.string.explore_songs_note), Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp), Type.second, Role.MUTED)
            }
            val shown = if (all) today.songs.size else minOf(SONGS_SHOWN, today.songs.size)
            items(shown, { "song-$it" }) { MusicTrackRow(today.songs, it) }
            if (shown < today.songs.size) {
                item("all") {
                    QuietButton(text(R.string.explore_all, today.songs.size), { all = true }, Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
                }
            }
        }
        if (today.artists.isNotEmpty()) {
            item("artists-title") { PartTitle(text(R.string.explore_artists)) }
            item("artists") { LazyRow { items(today.artists, NewArtist::channelId) { ArtistPanel(it) } } }
        }
        shelf("releases", { text(R.string.new_releases) }, today.releases, NewRelease::browseId) { _, release -> ReleaseTile(release) }
        moods(moods)
    }
}

private fun LazyListScope.moods(answer: Answer<List<MoodGroup>>) {
    val error = answer.error
    if (answer.value == null && error != null) item("moods-error") { Trouble(error) }
    for (group in answer.value.orEmpty()) {
        item("moods-${group.title}") { PartTitle(group.title) }
        items(group.moods.chunked(2), { row -> "mood-${row.first().id}" }) { row ->
            Row(Modifier.padding(horizontal = 16.dp, vertical = 4.dp), Arrangement.spacedBy(8.dp)) {
                for (mood in row) MoodButton(mood, Modifier.weight(1f))
                if (row.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun MoodButton(mood: Mood, modifier: Modifier) {
    val ui = LocalUi.current
    Box(
        modifier.clip(Shapes.card).ground(Role.RAISED).tap { ui.open(Route.Mood(mood.id)) }.heightIn(min = 56.dp)
            .padding(horizontal = 16.dp, vertical = 8.dp),
        Alignment.CenterStart,
    ) { Label(mood.title, style = Type.body.copy(fontWeight = FontWeight.Medium), lines = 2) }
}

@Composable
private fun Trouble(error: java.io.IOException) =
    Label(LocalContext.current.errorText(error), Modifier.padding(16.dp), Type.second, Role.DANGER)

/** Plays a list of YouTube Music from its beginning. A party has no such songs. */
@Composable
fun PlayListButton(songs: List<YtMusicTrack>, modifier: Modifier = Modifier) {
    val account = LocalAccount.current
    if (account.player.role == PlayerRole.PARTY) return
    val busy = account.instant.let { link -> link != null && songs.any { it.youtubeId != null && youtubeUrl(it.youtubeId) == link } }
    MainButton(
        text(R.string.play), { account.playList(songs) }, modifier, icon = Icons.PlayFilled, busy = busy,
        enabled = account.connectivity.online && songs.any { it.isAvailable },
    )
}

@Composable
private fun ArtistPanel(artist: NewArtist) {
    val ui = LocalUi.current
    Column(Modifier.width(320.dp)) {
        Row(
            Modifier.fillMaxWidth().clip(Shapes.card).tap { ui.open(Route.MusicArtist(artist.channelId)) }
                .padding(start = 16.dp, end = 8.dp, top = 4.dp, bottom = 4.dp),
            Arrangement.spacedBy(12.dp),
            Alignment.CenterVertically,
        ) {
            Remote(artist.thumbnailUrl, Modifier.size(56.dp), Shapes.round, Icons.User)
            Column(Modifier.weight(1f)) {
                Label(artist.name, style = Type.title, lines = 1)
                Label(text(R.string.explore_like, artist.similarTo), style = Type.second, role = Role.MUTED, lines = 1)
            }
        }
        for (index in artist.songs.indices) MusicTrackRow(artist.songs, index, swipes = false)
    }
}

@Composable
private fun listTitle(list: ExploreList): String = when {
    list.isDay -> text(R.string.explore_day_mix, list.number)
    list.isOfLastWeek() -> text(R.string.explore_last_week)
    else -> text(R.string.explore_week)
}

/** Opens the list; the button on the cover plays it. */
@Composable
private fun ListTile(list: ExploreList) {
    val account = LocalAccount.current
    val ui = LocalUi.current
    val key = "list ${list.id}"
    val title = listTitle(list)
    Tile(title, list.artists.joinToString(", "), Modifier.width(TILE_WIDTH), onClick = { ui.open(Route.ExploreList(list.id)) }) {
        Box(it, Alignment.BottomEnd) {
            RemoteCovers(list.covers, Modifier.fillMaxWidth())
            PlayOnCover(title, key) { account.playExploreList(list.id, key) }
        }
    }
}

/** A party plays single songs only. */
@Composable
private fun PlayOnCover(title: String, key: String, play: () -> Unit) {
    val account = LocalAccount.current
    if (account.player.role == PlayerRole.PARTY) return
    Box(Modifier.padding(8.dp)) {
        if (account.instant == key) {
            Box(Modifier.size(46.dp).ground(Role.ACCENT, Shapes.round), Alignment.Center) { Spinner(22.dp, Role.ON_ACCENT) }
        } else {
            IconButton(Icons.PlayFilled, "${text(R.string.play)}: $title", play, ground = Role.ACCENT, role = Role.ON_ACCENT)
        }
    }
}

/** Opens the album; the button on the cover plays it. */
@Composable
private fun ReleaseTile(release: NewRelease) {
    val account = LocalAccount.current
    val ui = LocalUi.current
    val key = "release ${release.browseId}"
    Tile(
        release.title, (listOf(kindName(release.kind)) + release.artists).joinToString(" · "), Modifier.width(TILE_WIDTH),
        onClick = { ui.open(Route.MusicAlbum(release.browseId)) },
    ) {
        Box(it, Alignment.BottomEnd) {
            Remote(release.thumbnailUrl, Modifier.fillMaxWidth(), Shapes.card)
            PlayOnCover(release.title, key) { account.playAlbum(release.browseId, key) }
        }
    }
}

/** The mixes of YouTube Music for a mood or a genre. */
@Composable
fun MoodPage(id: String) = Loaded<MoodPage>("/api/explore/moods/${escaped(id)}?language=${language()}") { mood ->
    val ui = LocalUi.current
    ListPage(mood.title, plain = true) {
        mood.groups.forEachIndexed { number, group ->
            shelf("group-$number", { group.title }, group.mixes, MixRef::id) { _, mix ->
                Tile(mix.title, "Mix", Modifier.width(TILE_WIDTH), onClick = { ui.open(Route.Mix(mix.id)) }) {
                    Remote(mix.thumbnailUrl, it, Shapes.card)
                }
            }
        }
    }
}

/** About 50 songs to listen to, and to keep some of them. */
@Composable
fun MixPage(id: String) = Loaded<Mix>("/api/explore/mixes/${escaped(id)}?language=${language()}", "library") { mix ->
    ListPage(mix.title) {
        item("head") {
            Column(Modifier.padding(horizontal = 16.dp).fillMaxWidth().hero().padding(16.dp), Arrangement.spacedBy(16.dp)) {
                Row(Modifier, Arrangement.spacedBy(16.dp), Alignment.Bottom) {
                    Remote(mix.thumbnailUrl, Modifier.size(124.dp), Shapes.card)
                    Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
                        Label("Mix · YouTube Music", style = Type.second)
                        Heading(mix.title, style = Type.large, lines = 3)
                        Label(plural(R.plurals.tracks, mix.songs.size), style = Type.second)
                    }
                }
                mix.description?.let { Label(it, style = Type.second) }
                PlayListButton(mix.songs)
            }
        }
        item("note") { Label(text(R.string.explore_mix_note), Modifier.padding(16.dp), Type.second, Role.MUTED) }
        items(mix.songs.size, { "song-$it" }) { MusicTrackRow(mix.songs, it) }
    }
}

/** A mix of the day or the songs of a week, to listen to, and to keep all of it as a playlist. */
@Composable
fun ExploreListPage(id: Long) = Loaded<ExploreList>("/api/explore/lists/$id", "library") { list ->
    val account = LocalAccount.current
    val title = listTitle(list)
    val day = remember(list.day) { LocalDate.parse(list.day).format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM)) }
    var makesPlaylist by remember { mutableStateOf(false) }
    ListPage(title) {
        item("head") {
            Column(Modifier.padding(horizontal = 16.dp).fillMaxWidth().hero().padding(16.dp), Arrangement.spacedBy(16.dp)) {
                Row(Modifier, Arrangement.spacedBy(16.dp), Alignment.Bottom) {
                    RemoteCovers(list.covers, Modifier.size(124.dp))
                    Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
                        Label(text(R.string.explore_lists), style = Type.second)
                        Heading(title, style = Type.large, lines = 3)
                        Label("${plural(R.plurals.tracks, list.songs.size)} · $day", style = Type.second)
                    }
                }
                Label(list.artists.joinToString(", "), style = Type.second)
                Row(Modifier, Arrangement.spacedBy(8.dp)) {
                    PlayListButton(list.songs)
                    QuietButton(text(R.string.radio_playlist), { makesPlaylist = true })
                }
            }
        }
        item("note") {
            Label(text(if (list.isDay) R.string.explore_day_note else R.string.explore_week_note), Modifier.padding(16.dp), Type.second, Role.MUTED)
        }
        items(list.songs.size, { "song-$it" }) { MusicTrackRow(list.songs, it) }
    }
    if (makesPlaylist) {
        PlaylistForm(text(R.string.explore_playlist_note), "$title · $day", { account.makePlaylist(list, it) }) { makesPlaylist = false }
    }
}
