package app.homejam.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.text.format.Formatter
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import app.homejam.App
import app.homejam.BuildConfig
import app.homejam.R
import app.homejam.net.SongNode
import app.homejam.offline.DownloadStatus
import app.homejam.offline.Downloads
import app.homejam.offline.OfflineSource
import app.homejam.offline.SongFormat
import kotlin.math.roundToInt
import kotlinx.coroutines.launch
import kotlinx.serialization.json.put

/** The pages of the settings, in the order of the list. */
enum class SettingsPart(val title: Int, val icon: ImageVector) {
    APPEARANCE(R.string.appearance, Icons.Palette),
    PLAYBACK(R.string.playback, Icons.Play),
    OFFLINE(R.string.offline, Icons.ArrowDownToLine),
    PRIVACY(R.string.privacy, Icons.Lock),
    ACCOUNT(R.string.account, Icons.CircleUserRound),
}

private val COLOR_NAMES = mapOf(
    "cover" to R.string.color_cover, "ocean" to R.string.color_ocean, "honey" to R.string.color_honey, "coral" to R.string.color_coral,
    "fir" to R.string.color_fir, "lilac" to R.string.color_lilac, "graphite" to R.string.color_graphite,
)

/** The way to every part, and what is needed most: the offline mode and a new version. */
@Composable
fun SettingsPage() {
    val account = LocalAccount.current
    val ui = LocalUi.current
    val update = (LocalContext.current.applicationContext as App).update
    val me = account.me
    val server = account.settings.server.orEmpty()
    val open = { part: SettingsPart -> ui.open(Route.SettingsOf(part.name)) }

    ListPage(text(R.string.settings), plain = true) {
        item("account") {
            Row(
                Modifier.padding(horizontal = 16.dp).padding(top = 8.dp).fillMaxWidth().ground(Role.SURFACE, Shapes.large).clip(Shapes.large)
                    .tap { open(SettingsPart.ACCOUNT) }.padding(16.dp),
                Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
            ) {
                Box(Modifier.size(52.dp).hero(Shapes.round), Alignment.Center) { Heading(me.username.take(1).uppercase()) }
                Column(Modifier.weight(1f)) {
                    Label(me.username, style = Type.title, lines = 1)
                    Label(server.substringAfter("://"), style = Type.second, role = Role.MUTED, lines = 1)
                }
                Glyph(Icons.ChevronRight, Role.MUTED, size = 18.dp)
            }
        }
        val offer = update.offer
        if (offer != null) item("update") { Group { UpdateOffer(update, offer) } }
        item("offline-mode") { Group { OfflineMode() } }
        item("parts") {
            Rows {
                WayRow(SettingsPart.APPEARANCE.icon, text(R.string.appearance), text(R.string.appearance_about)) { open(SettingsPart.APPEARANCE) }
                WayRow(SettingsPart.PLAYBACK.icon, text(R.string.playback), text(R.string.playback_about)) { open(SettingsPart.PLAYBACK) }
                WayRow(SettingsPart.OFFLINE.icon, text(R.string.offline), downloadsAbout(account.downloads)) { open(SettingsPart.OFFLINE) }
                WayRow(SettingsPart.PRIVACY.icon, text(R.string.privacy), text(R.string.privacy_about)) { open(SettingsPart.PRIVACY) }
            }
        }
        item("web") {
            Rows {
                if (me.role == "admin") {
                    WayRow(Icons.ServerCog, text(R.string.admin), text(R.string.admin_about), Icons.ExternalLink) { ui.browse("$server/admin") }
                }
                WayRow(Icons.Globe, text(R.string.open_web_app), text(R.string.web_app_note), Icons.ExternalLink) { ui.browse(server) }
            }
        }
        item("version") {
            Group {
                Fact(text(R.string.version), BuildConfig.VERSION_NAME)
                if (offer == null) UpdateCheck(update)
            }
        }
    }
}

@Composable
fun SettingsPartPage(part: SettingsPart) = when (part) {
    SettingsPart.APPEARANCE -> AppearancePage()
    SettingsPart.PLAYBACK -> PlaybackPage()
    SettingsPart.OFFLINE -> OfflinePage()
    SettingsPart.PRIVACY -> PrivacyPage()
    SettingsPart.ACCOUNT -> AccountPage()
}

@Composable
private fun AppearancePage() {
    val account = LocalAccount.current
    val me = account.me
    ListPage(text(R.string.appearance), plain = true) {
        item("theme") {
            Group(R.string.brightness) {
                Row(Modifier, Arrangement.spacedBy(8.dp)) {
                    for ((value, label) in listOf("system" to R.string.theme_system, "dark" to R.string.theme_dark, "light" to R.string.theme_light)) {
                        Chip(text(label), me.theme == value, { account.change(me.copy(theme = value)) { put("theme", value) } })
                    }
                }
            }
        }
        item("color") {
            Group(R.string.color) {
                FlowRow(Modifier.fillMaxWidth(), Arrangement.spacedBy(4.dp), Arrangement.spacedBy(8.dp)) {
                    for (value in Palette.SETTINGS) {
                        Swatch(value, me.color == value) { account.change(me.copy(color = value)) { put("color", value) } }
                    }
                }
                Label(text(R.string.appearance_note), style = Type.second, role = Role.MUTED)
            }
        }
    }
}

@Composable
private fun PlaybackPage() {
    val account = LocalAccount.current
    val me = account.me
    val online = account.connectivity.online
    ListPage(text(R.string.playback), plain = true) {
        item("sound") {
            Group {
                SwitchRow(text(R.string.normalize), me.normalizeVolume, { on ->
                    account.change(me.copy(normalizeVolume = on)) { put("normalize_volume", on) }
                }, note = text(R.string.normalize_note), enabled = online)
                CrossfadeSetting(me.crossfadeS, text(R.string.crossfade_note), { seconds ->
                    account.change(me.copy(crossfadeS = seconds)) { put("crossfade_s", seconds) }
                }, enabled = online)
            }
        }
        item("shuffle") {
            Group {
                SmartShuffleSetting(me.smartShuffleEvery) { every ->
                    account.change(me.copy(smartShuffleEvery = every)) { put("smart_shuffle_every", every) }
                }
            }
        }
        item("radio") {
            Group {
                SwitchRow(text(R.string.radio_list), me.showRadios, { on ->
                    account.change(me.copy(showRadios = on)) { put("show_radios", on) }
                }, note = text(R.string.radio_list_note), enabled = online)
            }
        }
        item("source") { SongSource() }
    }
}

@Composable
private fun OfflinePage() {
    val account = LocalAccount.current
    val sources = account.downloads.plan?.sources.orEmpty()
    var clears by remember { mutableStateOf(false) }
    ListPage(text(R.string.offline), plain = true) {
        item("offline") {
            Group {
                OfflineMode()
                SwitchRow(text(R.string.wifi_only), account.settings.wifiOnly, {
                    account.settings.changeWifiOnly(it)
                    account.downloads.networkChosen()
                }, note = text(R.string.wifi_only_note))
            }
        }
        item("downloads") { PartTitle(text(R.string.downloads_here)) }
        item("space") {
            Label(
                if (sources.isEmpty()) text(R.string.downloads_none) else downloadsAbout(account.downloads), Modifier.padding(horizontal = 16.dp),
                Type.second, if (account.downloads.status == DownloadStatus.FULL) Role.DANGER else Role.MUTED,
            )
        }
        if (sources.isNotEmpty()) {
            items(sources.sortedBy(OfflineSource::isSingle), OfflineSource::key) { DownloadRow(it, Modifier.animateItem()) }
            item("clear") {
                QuietButton(text(R.string.downloads_clear), { clears = true }, Modifier.padding(16.dp), Icons.Trash2, danger = true)
            }
        }
        item("place") { Group(R.string.storage_place) { StoragePlace(account.downloads) } }
    }
    if (clears) {
        Confirm(
            text(R.string.downloads_clear_title), text(R.string.remove_download_text), text(R.string.remove), { clears = false }, danger = true,
        ) { account.downloads.removeAll() }
    }
}

@Composable
private fun PrivacyPage() {
    val account = LocalAccount.current
    val me = account.me
    val online = account.connectivity.online
    var forgets by remember { mutableStateOf(false) }
    ListPage(text(R.string.privacy), plain = true) {
        item("private") {
            Group {
                SwitchRow(text(R.string.import_privately), me.importPrivate, { on ->
                    account.change(me.copy(importPrivate = on)) { put("import_private", on) }
                }, note = text(R.string.import_privately_note), enabled = online)
            }
        }
        item("memory") {
            Group(R.string.radio_memory) {
                Label(text(R.string.radio_memory_note), style = Type.second, role = Role.MUTED)
                QuietButton(text(R.string.radio_forget), { forgets = true }, Modifier.fillMaxWidth(), Icons.Trash2, online, danger = true)
            }
        }
    }
    if (forgets) {
        Confirm(text(R.string.radio_forget_title), text(R.string.radio_forget_text), text(R.string.delete), { forgets = false }, danger = true) {
            account.attempt {
                account.api.send("DELETE", "/api/radio/feedback")
                account.say(R.string.radio_forgotten)
                account.live.bump("radio")
            }
        }
    }
}

private enum class AccountQuestion { LOG_OUT, SERVER }

@Composable
private fun AccountPage() {
    val account = LocalAccount.current
    val app = LocalContext.current.applicationContext as App
    val online = account.connectivity.online
    var question by remember { mutableStateOf<AccountQuestion?>(null) }
    ListPage(text(R.string.account), plain = true) {
        item("account") {
            Group {
                Fact(text(R.string.username), account.me.username)
                Fact(text(R.string.server), account.settings.server.orEmpty().substringAfter("://"))
                QuietButton(text(R.string.change_server), { question = AccountQuestion.SERVER }, Modifier.fillMaxWidth(), enabled = online)
                QuietButton(text(R.string.log_out), { question = AccountQuestion.LOG_OUT }, Modifier.fillMaxWidth(), Icons.LogOut, online, danger = true)
            }
        }
        item("device") { Group(R.string.device_name) { DeviceName() } }
    }
    val close = { question = null }
    when (question) {
        AccountQuestion.LOG_OUT -> Confirm(text(R.string.log_out_title), text(R.string.log_out_text), text(R.string.log_out), close, danger = true) {
            app.scope.launch { app.logOut() }
        }
        AccountQuestion.SERVER -> Confirm(text(R.string.change_server_title), text(R.string.change_server_text), text(R.string.change_server), close) {
            app.scope.launch { app.changeServer() }
        }
        null -> Unit
    }
}

/** On the first page and with the downloads. */
@Composable
private fun OfflineMode() {
    val account = LocalAccount.current
    var leavesParty by remember { mutableStateOf(false) }
    SwitchRow(text(R.string.offline_mode), account.connectivity.offlineMode || account.goesOffline, {
        if (it && account.party.party != null) leavesParty = true else account.setOfflineMode(it)
    }, note = text(R.string.offline_mode_note), enabled = !account.goesOffline)
    if (leavesParty) {
        Confirm(text(R.string.offline_party_title), text(R.string.offline_party_text), text(R.string.offline_party_do), { leavesParty = false }) {
            account.setOfflineMode(true)
        }
    }
}

/** How much space the downloads need, and what holds them up. */
@Composable
private fun downloadsAbout(downloads: Downloads): String {
    val context = LocalContext.current
    if (downloads.plan?.sources.isNullOrEmpty()) return text(R.string.offline_about)
    val status = when (downloads.status) {
        DownloadStatus.SYNCING -> text(R.string.downloads_syncing)
        DownloadStatus.PAUSED -> text(R.string.downloads_paused)
        DownloadStatus.WIFI -> text(R.string.downloads_wifi)
        DownloadStatus.FULL -> text(R.string.downloads_full)
        DownloadStatus.MOVING -> text(R.string.downloads_moving)
        // `StoragePlace` says it.
        DownloadStatus.UNREACHABLE -> null
        DownloadStatus.IDLE -> null
    }
    val size = Formatter.formatShortFileSize(context, downloads.stored.values.sum())
    return listOfNotNull(text(R.string.downloads_space, size), status).joinToString(" · ")
}

/** A card of [WayRow]s. */
@Composable
private fun Rows(content: @Composable ColumnScope.() -> Unit) = Column(
    Modifier.padding(horizontal = 16.dp).padding(top = 12.dp).fillMaxWidth().ground(Role.SURFACE, Shapes.large).clip(Shapes.large)
        .padding(vertical = 6.dp),
    content = content,
)

/** Leads to a page of the settings, or with another [mark] out of the app. */
@Composable
private fun WayRow(icon: ImageVector, title: String, about: String, mark: ImageVector = Icons.ChevronRight, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().tap(onClick = onClick).padding(horizontal = 16.dp, vertical = 10.dp),
    Arrangement.spacedBy(14.dp),
    Alignment.CenterVertically,
) {
    Box(Modifier.size(40.dp).ground(Role.RAISED, Shapes.small), Alignment.Center) { Glyph(icon, Role.ACCENT, size = 20.dp) }
    Column(Modifier.weight(1f)) {
        Label(title, style = Type.title, lines = 1)
        Label(about, style = Type.second, role = Role.MUTED, lines = 2)
    }
    Glyph(mark, Role.MUTED, size = 18.dp)
}

@Composable
private fun Group(title: Int? = null, content: @Composable ColumnScope.() -> Unit) {
    if (title != null) PartTitle(text(title))
    Column(
        Modifier.padding(horizontal = 16.dp).padding(top = if (title == null) 12.dp else 0.dp).fillMaxWidth().ground(Role.SURFACE, Shapes.large).padding(16.dp),
        Arrangement.spacedBy(12.dp), content = content,
    )
}

@Composable
private fun Fact(name: String, value: String) = Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(16.dp)) {
    Label(name, Modifier.weight(1f), role = Role.MUTED)
    Label(value, style = Type.title, lines = 1)
}

@Composable
private fun Swatch(setting: String, chosen: Boolean, onClick: () -> Unit) {
    val name = text(COLOR_NAMES.getValue(setting))
    val cover = LocalAccount.current.player.current?.coverColor
    val color = Palette.of(setting, cover, true)[Role.ACCENT]
    val end = Palette.of(setting, cover, true)[Role.HERO]
    Column(
        Modifier.clip(Shapes.card).tap(onClick = onClick).padding(6.dp).semantics { contentDescription = name },
        Arrangement.spacedBy(6.dp),
        Alignment.CenterHorizontally,
    ) {
        Box(
            Modifier.size(48.dp).clip(Shapes.round).drawBehind {
                drawRect(androidx.compose.ui.graphics.Brush.linearGradient(listOf(color, end)))
            },
            Alignment.Center,
        ) { if (chosen) Box(Modifier.size(28.dp).ground(Role.CANVAS, Shapes.round), Alignment.Center) { Glyph(Icons.Check, Role.TEXT, size = 18.dp) } }
        Label(name, style = Type.small, role = if (chosen) Role.TEXT else Role.MUTED)
    }
}

/** For the own music in the settings, for a party in its panel. 0 is off. */
@Composable
fun CrossfadeSetting(seconds: Int, note: String, onSet: (Int) -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) = Column(modifier) {
    SwitchRow(text(R.string.crossfade), seconds > 0, { onSet(if (it) 5 else 0) }, note = note, enabled = enabled)
    if (seconds > 0) {
        SettledSlider(
            seconds.toFloat(), text(R.string.crossfade_length), 1f..12f, steps = 10,
            text = { Label("${it.toInt()} s", Modifier.widthIn(min = 36.dp), Type.second.tabular) },
        ) { onSet(it.toInt()) }
    }
}

/** From where the songs of this device come first. Nothing without a node that sends songs. */
@Composable
private fun SongSource() {
    val settings = LocalAccount.current.settings
    val nodes = rememberAnswer<List<SongNode>>("/api/nodes/listening", "me").value.orEmpty()
    if (nodes.isEmpty()) return
    val chosen = settings.songSource
    val choices = listOf<Pair<String?, String>>(null to text(R.string.song_source_auto), "server" to text(R.string.song_source_server)) +
        nodes.map { "${it.id}" to if (it.ready) it.name else text(R.string.song_source_away, it.name) }
    // The node may have been removed meanwhile.
    val known = choices.any { it.first == chosen }
    Group {
        Label(text(R.string.song_source), style = Type.title)
        Label(text(R.string.song_source_note), style = Type.second, role = Role.MUTED)
        Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
            for ((source, name) in choices) {
                Chip(name, if (known) source == chosen else source == null, { settings.chooseSongSource(source) })
            }
        }
    }
}

/** How many songs of the list come between two suggestions. */
@Composable
private fun SmartShuffleSetting(every: Int, onSet: (Int) -> Unit) = Column {
    Label(text(R.string.shuffle_smart), style = Type.title)
    Label(text(R.string.smart_every_note), style = Type.second, role = Role.MUTED)
    SettledSlider(
        every.toFloat(), text(R.string.smart_every), 1f..10f, steps = 8,
        text = { Label(plural(R.plurals.smart_every_songs, it.roundToInt()), Modifier.widthIn(min = 112.dp), Type.second.tabular) },
    ) { onSet(it.roundToInt()) }
}

/** The picker of the system, without the clouds: songs must be readable without a connection. */
private class PickFolder : ActivityResultContracts.OpenDocumentTree() {
    override fun createIntent(context: Context, input: Uri?): Intent =
        super.createIntent(context, input).putExtra(Intent.EXTRA_LOCAL_ONLY, true)
}

@Composable
private fun StoragePlace(downloads: Downloads) {
    val scope = rememberCoroutineScope()
    var failed by remember { mutableStateOf(false) }
    val picker = rememberLauncherForActivityResult(PickFolder()) { picked ->
        if (picked != null) scope.launch { failed = !downloads.useFolder(picked) }
    }
    // The card may be back.
    LaunchedEffect(Unit) { downloads.lookAgain() }
    Label(downloads.folder ?: text(R.string.storage_app), style = Type.title)
    if (downloads.status == DownloadStatus.UNREACHABLE) Label(text(R.string.storage_unreachable), style = Type.second, role = Role.DANGER)
    if (failed) Label(text(R.string.storage_failed), style = Type.second, role = Role.DANGER)
    QuietButton(text(R.string.storage_choose), {
        failed = try {
            picker.launch(null)
            false
        } catch (_: ActivityNotFoundException) {
            true
        }
    }, Modifier.fillMaxWidth())
    if (downloads.folder != null) {
        QuietButton(text(R.string.storage_use_app), { scope.launch { downloads.useApp() } }, Modifier.fillMaxWidth())
    }
    val account = LocalAccount.current
    if (downloads.folder != null && account.me.hasSongFiles) {
        Label(text(R.string.storage_folder_note), style = Type.second, role = Role.MUTED)
        SongFormats(account.settings.songFormat) {
            account.settings.chooseSongFormat(it)
            downloads.formatChanged()
        }
    } else {
        Label(text(R.string.storage_note), style = Type.second, role = Role.MUTED)
    }
}

@Composable
private fun SongFormats(chosen: SongFormat, onChoose: (SongFormat) -> Unit) = Column(Modifier, Arrangement.spacedBy(8.dp)) {
    Label(text(R.string.song_format), style = Type.title)
    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
        for ((format, name) in FORMAT_NAMES) Chip(text(name), format == chosen, { onChoose(format) })
    }
    val note = when (chosen) {
        SongFormat.AAC -> R.string.song_format_aac_note
        SongFormat.BEST -> R.string.song_format_best_note
        SongFormat.MP3 -> R.string.song_format_mp3_note
    }
    Label(text(note), style = Type.second, role = Role.MUTED)
}

private val FORMAT_NAMES = listOf(
    SongFormat.AAC to R.string.song_format_aac, SongFormat.BEST to R.string.song_format_best, SongFormat.MP3 to R.string.song_format_mp3,
)

@Composable
private fun DeviceName() {
    val account = LocalAccount.current
    val focus = LocalFocusManager.current
    var name by remember { mutableStateOf(account.settings.deviceName) }
    val changed = name.trim() != account.settings.deviceName
    fun save() {
        account.rename(name)
        name = account.settings.deviceName
        focus.clearFocus()
    }
    Field(name, { name = it }, text(R.string.device_name), keyboard = KeyboardOptions(imeAction = ImeAction.Done), onDone = { save() }) {
        if (changed) IconButton(Icons.Check, text(R.string.save), ::save, role = Role.ACCENT)
    }
    Label(text(R.string.device_name_note), style = Type.second, role = Role.MUTED)
}

/** One download; swiped away it is deleted from this device. */
@Composable
private fun DownloadRow(source: OfflineSource, modifier: Modifier) {
    val account = LocalAccount.current
    val ui = LocalUi.current
    val progress = account.downloads.progress(source.key)
    val remove = SwipeAction(Icons.Trash2, text(R.string.remove_download), danger = true, dismisses = true) { account.downloads.remove(source.key) }
    val id = source.key.substringAfter(':').toLongOrNull()
    val route = when (source.key.substringBefore(':')) {
        "liked" -> Route.Liked
        "playlist" -> id?.let(Route::Playlist)
        "album" -> id?.let(Route::Album)
        else -> null
    }
    SwipeRow(remove, remove, modifier) {
        ResultRow(
            if (source.key == OfflineSource.LIKED) text(R.string.liked_songs) else source.name,
            if (source.isSingle) source.tracks.firstOrNull()?.artist?.name else progress?.let { "${it.done} / ${it.total}" },
            onClick = route?.let { { ui.open(it) } },
            trailing = {
                if (progress?.complete == false) Ring(progress.done.toFloat() / progress.total, 22.dp) else Glyph(Icons.Check, Role.ACCENT)
                Spacer(Modifier.size(8.dp))
            },
        ) {
            val playlist = source.playlist
            if (playlist != null) PlaylistCover(playlist, it) else Cover(source.tracks.firstOrNull { track -> track.cover != null }, it)
        }
    }
}
