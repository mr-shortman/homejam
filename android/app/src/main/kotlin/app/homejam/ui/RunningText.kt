package app.homejam.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.drawscope.ContentDrawScope
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

/** Between the end of the line and its second copy. */
private val GAP = 48.dp
private val FADE = 16.dp

/** Way per second. */
private val SPEED = 32.dp

/** Before every round, so that the beginning can be read. */
private const val WAIT_MS = 2500L

/**
 * One line. Text that is too long for its place waits, then runs to the left until its second copy stands where the first one began,
 * and starts again from there. The same numbers as in `Marquee.swift`.
 */
@Composable
fun RunningHeading(text: String, style: TextStyle) {
    // Without animations the text is cut off.
    if (LocalCalm.current) return Heading(text, style = style, lines = 1)
    val density = LocalDensity.current
    var line by remember(text) { mutableIntStateOf(0) }
    var place by remember(text) { mutableIntStateOf(0) }
    val shift = remember(text) { Animatable(0f) }
    LaunchedEffect(shift, line, place, density) {
        shift.snapTo(0f)
        if (line <= place) return@LaunchedEffect
        val round = line + with(density) { GAP.toPx() }
        val duration = (round / with(density) { SPEED.toPx() } * 1000).toInt()
        while (true) {
            delay(WAIT_MS)
            shift.animateTo(round, tween(duration, easing = LinearEasing))
            shift.snapTo(0f)
        }
    }
    Heading(
        text,
        Modifier
            .graphicsLayer {
                // The edges fade the text only, not what is behind it.
                compositingStrategy = if (line > place) CompositingStrategy.Offscreen else CompositingStrategy.Auto
                clip = line > place
            }
            .drawWithContent { if (line > place) drawRunning(line + GAP.toPx(), shift.value) else drawContent() }
            .layout { measurable, constraints ->
                val whole = measurable.measure(constraints.copy(minWidth = 0, maxWidth = Constraints.Infinity))
                line = whole.width
                place = constraints.maxWidth
                layout(whole.width.coerceIn(constraints.minWidth, constraints.maxWidth), whole.height) { whole.place(0, 0) }
            },
        style, lines = 1,
    )
}

private fun ContentDrawScope.drawRunning(round: Float, shift: Float) {
    translate(left = -shift) { this@drawRunning.drawContent() }
    translate(left = round - shift) { this@drawRunning.drawContent() }
    val fade = FADE.toPx()
    // No fade at the beginning while the line stands: its first letter is clear.
    val start = (minOf(shift, round - shift) / 12.dp.toPx()).coerceIn(0f, 1f)
    drawRect(
        Brush.horizontalGradient(listOf(Color.Black.copy(alpha = 1 - start), Color.Black), 0f, fade),
        size = Size(fade, size.height), blendMode = BlendMode.DstIn,
    )
    drawRect(
        Brush.horizontalGradient(listOf(Color.Black, Color.Transparent), size.width - fade, size.width),
        Offset(size.width - fade, 0f), Size(fade, size.height), blendMode = BlendMode.DstIn,
    )
}
