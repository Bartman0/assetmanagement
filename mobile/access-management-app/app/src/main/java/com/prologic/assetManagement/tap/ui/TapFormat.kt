package com.prologic.assetManagement.tap.ui

import com.prologic.assetManagement.util.UTC
import java.text.NumberFormat
import java.text.SimpleDateFormat
import java.util.*

/** Shown for a value the tap has not sent (yet). */
const val MISSING_VALUE = "—"

/**
 * Formats a number the way the other screens do: NumberFormat in the UI locale, which gives
 * Devanagari digits in the Nepali UI.
 */
fun formatNumber(value: Double, decimals: Int, locale: Locale): String =
    NumberFormat.getNumberInstance(locale).apply {
        minimumFractionDigits = decimals
        maximumFractionDigits = decimals
    }.format(value)

/** Battery or solar voltage: "12.60 V". */
fun formatVolts(value: Double?, locale: Locale): String =
    value?.let { formatNumber(it, 2, locale) + " V" } ?: MISSING_VALUE

/** Signal strength: "-71 dBm". */
fun formatDbm(value: Double?, locale: Locale): String =
    value?.let { formatNumber(it, 0, locale) + " dBm" } ?: MISSING_VALUE

/** Litres: "1,234 L". */
fun formatLitres(value: Double?, locale: Locale): String =
    value?.let { formatNumber(it, 0, locale) + " L" } ?: MISSING_VALUE

/** A count, e.g. dispenses today. */
fun formatCount(value: Int?, locale: Locale): String =
    value?.let { NumberFormat.getIntegerInstance(locale).format(it.toLong()) } ?: MISSING_VALUE

/** "2026-12-30 08:15 UTC"; always ASCII digits and UTC, whatever the device's zone. */
fun formatUtcDateTime(date: Date): String =
    SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).apply { timeZone = UTC }.format(date) + " UTC"

/** A short UTC day label for the chart, e.g. "30 Dec" (month name in [locale]). */
fun formatUtcDayLabel(date: Date, locale: Locale): String =
    SimpleDateFormat("d MMM", locale).apply { timeZone = UTC }.format(date)

/** How long ago a tap was last heard from. */
sealed class LastSeen {
    object Never : LastSeen()
    object JustNow : LastSeen()
    data class MinutesAgo(val minutes: Long) : LastSeen()
    data class HoursAgo(val hours: Long) : LastSeen()
    data class DaysAgo(val days: Long) : LastSeen()
    /** Longer ago than a week: the UTC date-time. */
    data class At(val utc: String) : LastSeen()
}

fun lastSeen(at: Date?, now: Date): LastSeen {
    if (at == null) return LastSeen.Never
    val minutes = (now.time - at.time) / 60_000L
    return when {
        minutes < 1 -> LastSeen.JustNow // also a clock that is a little ahead
        minutes < 60 -> LastSeen.MinutesAgo(minutes)
        minutes < 24 * 60 -> LastSeen.HoursAgo(minutes / 60)
        minutes < 7 * 24 * 60 -> LastSeen.DaysAgo(minutes / (24 * 60))
        else -> LastSeen.At(formatUtcDateTime(at))
    }
}
