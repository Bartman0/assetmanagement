package com.prologic.assetManagement.tap

import com.prologic.assetManagement.R
import com.prologic.assetManagement.tap.data.TapState
import com.prologic.assetManagement.tap.ui.OkabeIto
import com.prologic.assetManagement.tap.ui.tapChipStyle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The status chip must never rely on colour alone (the user is red-green colourblind). */
class TapStatusChipTest {

    @Test
    fun statusFromServer() {
        assertEquals(TapState.OK, TapState.from("ok"))
        assertEquals(TapState.WARNING, TapState.from("warning"))
        assertEquals(TapState.SILENT, TapState.from("silent"))
        assertEquals(TapState.UNASSIGNED, TapState.from("unassigned"))
        assertEquals(TapState.OK, TapState.from(" OK "))
        assertEquals(TapState.UNKNOWN, TapState.from("broken"))
        assertEquals(TapState.UNKNOWN, TapState.from(""))
        assertEquals(TapState.UNKNOWN, TapState.from(null))
    }

    @Test
    fun eachStatusHasItsOwnTextAndIcon() {
        assertEquals(R.string.tap_status_ok, tapChipStyle(TapState.OK).label)
        assertEquals(R.drawable.ic_tap_status_ok, tapChipStyle(TapState.OK).icon)
        assertEquals(R.string.tap_status_warning, tapChipStyle(TapState.WARNING).label)
        assertEquals(R.drawable.ic_tap_status_warning, tapChipStyle(TapState.WARNING).icon)
        assertEquals(R.string.tap_status_silent, tapChipStyle(TapState.SILENT).label)
        assertEquals(R.drawable.ic_tap_status_silent, tapChipStyle(TapState.SILENT).icon)
        assertEquals(R.string.tap_status_unassigned, tapChipStyle(TapState.UNASSIGNED).label)
        assertEquals(R.drawable.ic_tap_status_unassigned, tapChipStyle(TapState.UNASSIGNED).icon)

        val styles = TapState.values().map { tapChipStyle(it) }
        assertEquals("labels differ", styles.size, styles.map { it.label }.toSet().size)
        assertEquals("icons differ", styles.size, styles.map { it.icon }.toSet().size)
    }

    @Test
    fun coloursComeFromOkabeIto() {
        assertEquals(OkabeIto.BLUE, tapChipStyle(TapState.OK).background)
        assertEquals(OkabeIto.ORANGE, tapChipStyle(TapState.WARNING).background)
        assertEquals(OkabeIto.VERMILLION, tapChipStyle(TapState.SILENT).background)
        assertEquals(OkabeIto.GREY, tapChipStyle(TapState.UNASSIGNED).background)
        assertEquals(OkabeIto.GREY, tapChipStyle(TapState.UNKNOWN).background)

        val allowed = setOf(0x0072B2, 0xE69F00, 0xD55E00, 0x999999, 0x000000, 0xFFFFFF)
        for (state in TapState.values()) {
            val style = tapChipStyle(state)
            assertTrue("$state background", (style.background and 0xFFFFFF) in allowed)
            assertTrue("$state content", (style.content and 0xFFFFFF) in allowed)
        }
    }

    @Test
    fun textIsReadableOnTheFill() {
        for (state in TapState.values()) {
            val style = tapChipStyle(state)
            assertTrue("$state contrast", contrast(style.background, style.content) >= 4.5)
        }
    }

    /** WCAG contrast ratio of two opaque colours. */
    private fun contrast(a: Int, b: Int): Double {
        fun channel(c: Int): Double {
            val s = c / 255.0
            return if (s <= 0.03928) s / 12.92 else Math.pow((s + 0.055) / 1.055, 2.4)
        }
        fun luminance(c: Int) =
            0.2126 * channel(c shr 16 and 0xFF) + 0.7152 * channel(c shr 8 and 0xFF) + 0.0722 * channel(c and 0xFF)
        val (l1, l2) = listOf(luminance(a), luminance(b)).sortedDescending()
        return (l1 + 0.05) / (l2 + 0.05)
    }
}
