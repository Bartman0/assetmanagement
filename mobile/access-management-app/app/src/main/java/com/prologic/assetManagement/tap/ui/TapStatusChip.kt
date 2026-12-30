package com.prologic.assetManagement.tap.ui

import androidx.annotation.ColorInt
import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import com.prologic.assetManagement.R
import com.prologic.assetManagement.tap.data.TapState

/**
 * Okabe-Ito colours, which stay apart for red-green colourblind people. Colour is never the only
 * cue: every status also has its own text and icon.
 */
object OkabeIto {
    @ColorInt val BLUE = 0xFF0072B2.toInt()
    @ColorInt val ORANGE = 0xFFE69F00.toInt()
    @ColorInt val VERMILLION = 0xFFD55E00.toInt()
    @ColorInt val GREY = 0xFF999999.toInt()
    @ColorInt val BLACK = 0xFF000000.toInt()
    @ColorInt val WHITE = 0xFFFFFFFF.toInt()
}

/** How a tap status chip looks: text, icon, fill and the colour of text and icon on that fill. */
data class TapChipStyle(
    @StringRes val label: Int,
    @DrawableRes val icon: Int,
    @ColorInt val background: Int,
    @ColorInt val content: Int
)

fun tapChipStyle(state: TapState): TapChipStyle = when (state) {
    TapState.OK -> TapChipStyle(R.string.tap_status_ok, R.drawable.ic_tap_status_ok, OkabeIto.BLUE, OkabeIto.WHITE)
    TapState.WARNING -> TapChipStyle(R.string.tap_status_warning, R.drawable.ic_tap_status_warning, OkabeIto.ORANGE, OkabeIto.BLACK)
    TapState.SILENT -> TapChipStyle(R.string.tap_status_silent, R.drawable.ic_tap_status_silent, OkabeIto.VERMILLION, OkabeIto.BLACK)
    // Never sent to the app, but shown neutrally if it is.
    TapState.UNASSIGNED -> TapChipStyle(R.string.tap_status_unassigned, R.drawable.ic_tap_status_unassigned, OkabeIto.GREY, OkabeIto.BLACK)
    TapState.UNKNOWN -> TapChipStyle(R.string.tap_status_unknown, R.drawable.ic_tap_status_unknown, OkabeIto.GREY, OkabeIto.BLACK)
}
