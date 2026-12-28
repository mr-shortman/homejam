package app.homejam.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Checkbox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.homejam.R
import app.homejam.net.Device
import app.homejam.player.PlayerRole

fun deviceIcon(type: String): ImageVector = when (type) {
    "phone" -> Icons.Smartphone
    "tablet" -> Icons.Tablet
    "desktop" -> Icons.Laptop
    "cast" -> Icons.Cast
    "player" -> Icons.MonitorSpeaker
    else -> Icons.Speaker
}

/** Where the music plays; during a party its speakers and people take this place. */
@Composable
fun DevicesSheet(onClose: () -> Unit) = Sheet(onClose, whole = true) {
    val account = LocalAccount.current
    val party = account.party.party
    TakeSpeaker()
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
        Arrangement.spacedBy(6.dp),
    ) {
        if (party != null) {
            PartyPanel(party)
            return@Column
        }
        Heading(text(R.string.devices), Modifier.padding(horizontal = 8.dp, vertical = 8.dp))
        Devices(onClose)
        PartyEntrance()
    }
}

/** Asks before a speaker is taken from somebody. */
@Composable
private fun TakeSpeaker() {
    val account = LocalAccount.current
    val question = account.speakerQuestion ?: return
    val uses = question.speakers.map { text(R.string.speaker_used, it.user, it.name) }
    Confirm(
        text(R.string.speaker_take_title),
        (uses + text(R.string.speaker_take_text)).joinToString("\n"),
        text(R.string.speaker_take),
        { account.speakerQuestion = null },
        onConfirm = question.run,
    )
}

@Composable
private fun Devices(onClose: () -> Unit) {
    val account = LocalAccount.current
    val player = account.player
    val target = player.target
    val devices = rememberAnswer<List<Device>>("/api/devices", "devices").value.orEmpty()
    fun move(run: suspend () -> Unit) {
        onClose()
        account.attempt(run = run)
    }
    val local = player.role == PlayerRole.LOCAL
    DeviceRow(account.settings.deviceName, text(R.string.this_device), Icons.Smartphone, local, true) {
        if (!local) move { account.sync.transferHere() }
    }
    if (local) Volume(player.volume, account.sync::setVolume)
    for (device in devices) {
        // This app once more, or an earlier start of it.
        if (device.id == account.api.clientId || device.deviceId == account.settings.deviceId) continue
        fun plays(other: Device) = !local && target?.plays(other) == true
        val active = plays(device)
        val note = if (device.online) null else text(R.string.not_reachable)
        // The speakers that can play together with this one, and those of them that do.
        val group = devices.filter { it.groupKey != null && it.groupKey == device.groupKey && (it.online || plays(it)) }
        val rest = group.filter { it.id != device.id && plays(it) }
        val together = if (group.size < 2 || device !in group) null else Together(active, !active || rest.isNotEmpty()) {
            val wanted = (if (active) rest else rest + device).map(Device::id)
            account.takeSpeaker { take -> account.sync.transfer("output", wanted.first(), wanted.drop(1), take) }
        }
        DeviceRow(device.name, note, deviceIcon(device.type), active, device.online, together) {
            if (!active || rest.isNotEmpty()) {
                account.takeSpeaker(onClose) { take -> account.sync.transfer(device.kind, device.id, take = take) }
            }
        }
        val volume = target?.volume
        if (active && target?.id == device.id && volume != null) Volume(volume, account.sync::setVolume)
    }
    if (devices.none { it.id != account.api.clientId && it.deviceId != account.settings.deviceId }) {
        Label(text(R.string.devices_note), Modifier.padding(8.dp), Type.second, Role.MUTED)
    }
}

/** The tick of a speaker that can play together with others. */
private class Together(val on: Boolean, val enabled: Boolean, val onChange: () -> Unit)

@Composable
private fun DeviceRow(
    name: String,
    note: String?,
    icon: ImageVector,
    active: Boolean,
    enabled: Boolean,
    together: Together? = null,
    onClick: () -> Unit,
) {
    val base = Modifier.fillMaxWidth().alpha(if (enabled) 1f else 0.45f).clip(Shapes.card)
    Row(
        (if (active) base.hero(Shapes.card) else base).tap(enabled, onClick = onClick)
            .heightIn(min = 64.dp).padding(horizontal = 16.dp, vertical = 8.dp),
        Arrangement.spacedBy(16.dp),
        Alignment.CenterVertically,
    ) {
        Glyph(icon, Role.TEXT, size = 24.dp)
        Column(Modifier.weight(1f)) {
            Label(name, style = Type.title, lines = 1)
            if (note != null) Label(note, style = Type.second, role = Role.MUTED, lines = 1)
        }
        if (active) PlayingBars(LocalAccount.current.player.isPlaying)
        if (together != null) {
            val label = text(R.string.speaker_together, name)
            Checkbox(together.on, { together.onChange() }, Modifier.semantics { contentDescription = label }, together.enabled)
        }
    }
}

@Composable
fun Volume(volume: Float, onChange: (Float) -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    // Where the finger is: the answer of a speaker comes a little later.
    var dragged by remember { mutableStateOf<Float?>(null) }
    Row(modifier.fillMaxWidth().padding(horizontal = 16.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        Glyph(Icons.Volume1, Role.MUTED, size = 20.dp)
        LevelSlider(
            dragged ?: volume,
            {
                dragged = it
                onChange(it)
            },
            text(R.string.volume), Modifier.weight(1f), enabled = enabled, onDone = { dragged = null },
        )
        Glyph(Icons.Volume2, Role.MUTED, size = 20.dp)
    }
}
