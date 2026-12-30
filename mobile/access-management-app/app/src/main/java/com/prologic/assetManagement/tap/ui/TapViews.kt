package com.prologic.assetManagement.tap.ui

import android.content.Context
import android.content.res.ColorStateList
import androidx.core.content.ContextCompat
import com.google.android.material.chip.Chip
import com.prologic.assetManagement.R
import com.prologic.assetManagement.tap.data.TapState

/** Shows [state] on a chip: text and icon always, colour only as an extra cue. */
fun Chip.showTapState(state: TapState) {
    val style = tapChipStyle(state)
    text = context.getString(style.label)
    chipIcon = ContextCompat.getDrawable(context, style.icon)
    isChipIconVisible = true
    chipIconTint = ColorStateList.valueOf(style.content)
    chipBackgroundColor = ColorStateList.valueOf(style.background)
    setTextColor(style.content)
    isClickable = false
    isCheckable = false
    isFocusable = false
}

fun LastSeen.toText(context: Context): String = when (this) {
    LastSeen.Never -> context.getString(R.string.tap_last_seen_never)
    LastSeen.JustNow -> context.getString(R.string.tap_last_seen_just_now)
    is LastSeen.MinutesAgo -> context.getString(R.string.tap_last_seen_minutes, minutes)
    is LastSeen.HoursAgo -> context.getString(R.string.tap_last_seen_hours, hours)
    is LastSeen.DaysAgo -> context.getString(R.string.tap_last_seen_days, days)
    is LastSeen.At -> utc
}
