/*
 * <Asset Management Water System for managing water system assets like
 * finance, maintenance and supply by Community Level.>
 *     Copyright (C) <2021>  <Smart Tech Solution PVT. LTD.>
 *     This program is free software: you can redistribute it and/or
 * modify it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *     This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Affero General Public License for more details.
 *     You should have received a copy of the GNU Affero General Public
 * License along with this program.  If not, see
 * <https://www.gnu.org/licenses/>.
 * Smart Tech Solution Pvt. Ltd.
 * Bhakti Thapa Sadak, New Baneshwor,
 * Kathmandu, Nepal
 * Tel: +977-01-5245027
 * Email: info@smarttech.com.np
 * Website: http://www.smarttech.com.np/
 */
package com.prologic.assetManagement.util

import com.prologic.assetManagement.AssetManagementApp
import java.text.DateFormatSymbols
import java.text.SimpleDateFormat
import java.util.*

/*
 * All calendar days in the app are Gregorian, and the reference for "today" and for the day a
 * moment falls on is UTC (see docs/plan-remove-nepali-calendar.md). A calendar day is held in a
 * [Date] at UTC midnight, and is always formatted and stepped with a UTC calendar, never with the
 * device's time zone.
 */

val UTC: TimeZone = TimeZone.getTimeZone("UTC")

private const val SERVER_DATE_PATTERN = "yyyy-MM-dd"

/**
 * A formatter in UTC. Locale.US keeps the digits ASCII whatever the UI language is (a Nepali
 * locale would otherwise give Devanagari digits). SimpleDateFormat is not thread-safe, so every
 * call gets its own instance.
 */
private fun utcFormat(pattern: String, locale: Locale = Locale.US): SimpleDateFormat =
    SimpleDateFormat(pattern, locale).apply {
        timeZone = UTC
        isLenient = false
    }

private fun utcCalendar(date: Date? = null): Calendar =
    Calendar.getInstance(UTC, Locale.US).apply {
        if (date != null) time = date
    }

/** The locale of the app's UI language (English or Nepali), for month names. */
fun uiLocale(): Locale = LocaleUtil.getLocaleFromPrefCode(AssetManagementApp.userPreference)

/** "December, 2026" (or the Nepali name of the Gregorian month) for the UTC month of [now]. */
fun getMonthAndYear(now: Date = Date(), locale: Locale = uiLocale()): String =
    getMonthNameFromMonth(now.getMonthOnly().toInt(), locale) + ", " + now.yearOnly()

/** The UTC month of this moment, two digits: "01".."12". */
fun Date.getMonthOnly(): String = utcFormat("MM").format(this)

/** The UTC year of this moment: "2026". */
fun Date.yearOnly(): String = utcFormat("yyyy").format(this)

/** The UTC date of this moment as the server wants it: "2026-12-30". */
fun Date.getServerDateFormat(): String = utcFormat(SERVER_DATE_PATTERN).format(this)

/** Parses a server date ("2026-12-30") to UTC midnight of that day. */
fun parseServerDate(date: String): Date = utcFormat(SERVER_DATE_PATTERN).parse(date)!!

/**
 * The day MaterialDatePicker reports (UTC midnight in milliseconds) as a server date. It is
 * formatted in UTC, so the device's time zone cannot move it to the day before or after.
 */
fun utcMillisToServerDate(utcMillis: Long): String = Date(utcMillis).getServerDateFormat()

/** The name of a Gregorian month, [month] 1..12, in the given locale ("ne" gives Nepali names). */
fun getMonthNameFromMonth(month: Int, locale: Locale = uiLocale()): String =
    DateFormatSymbols.getInstance(locale).months[month - 1]

/** The current UTC month, "01".."12". */
fun getCurrentMonthOnly(now: Date = Date()): String = now.getMonthOnly()

/** The current UTC year. */
fun getCurrentYearOnly(now: Date = Date()): String = now.yearOnly()

/** UTC midnight of the first day of the given month; [month] is 1..12. */
fun getDateFromYearAndMonth(year: String, month: String): Date =
    utcCalendar().apply {
        clear()
        set(year.toInt(), month.toInt() - 1, 1)
    }.time

/** UTC midnight of the first day of the month [months] months after this moment's UTC month. */
fun Date.monthStartPlus(months: Int): Date =
    utcCalendar(this).apply {
        set(get(Calendar.YEAR), get(Calendar.MONTH), 1, 0, 0, 0)
        set(Calendar.MILLISECOND, 0)
        add(Calendar.MONTH, months)
    }.time

/** UTC midnight of the Sunday that starts this moment's week, [weeks] weeks later. */
fun Date.weekStartPlus(weeks: Int): Date =
    utcCalendar(this).apply {
        set(get(Calendar.YEAR), get(Calendar.MONTH), get(Calendar.DAY_OF_MONTH), 0, 0, 0)
        set(Calendar.MILLISECOND, 0)
        add(Calendar.DAY_OF_MONTH, Calendar.SUNDAY - get(Calendar.DAY_OF_WEEK) + 7 * weeks)
    }.time

/** The seven server dates, Sunday to Saturday, of the UTC week this moment falls in. */
fun Date.getCurrentWeekRange(): List<String> {
    val calendar = utcCalendar(weekStartPlus(0))
    return (0..6).map {
        val day = calendar.time.getServerDateFormat()
        calendar.add(Calendar.DAY_OF_MONTH, 1)
        day
    }
}

/**
 * Parses an ISO 8601 date-time as the API sends it, e.g. "2026-12-30T08:15:00.123456Z" or
 * "2026-12-30T14:00:00+05:45", to the moment it names. Fractions beyond milliseconds are dropped.
 * A value without an offset is taken as UTC. Written by hand because minSdk 21 has neither
 * java.time nor SimpleDateFormat's 'X' pattern.
 */
fun parseIsoDateTime(value: String): Date {
    val match = ISO_DATE_TIME.matchEntire(value.trim())
        ?: throw IllegalArgumentException("Not an ISO 8601 date-time: $value")
    val g = match.groupValues
    val millis = g[7].takeIf { it.isNotEmpty() }?.padEnd(3, '0')?.take(3)?.toInt() ?: 0
    val calendar = utcCalendar().apply {
        clear()
        isLenient = false
        set(g[1].toInt(), g[2].toInt() - 1, g[3].toInt(), g[4].toInt(), g[5].toInt(), g[6].toInt())
        set(Calendar.MILLISECOND, millis)
    }
    val offsetMinutes = when {
        g[8].isEmpty() || g[8] == "Z" || g[8] == "z" -> 0
        else -> (if (g[9] == "-") -1 else 1) * (g[10].toInt() * 60 + g[11].toInt())
    }
    return Date(calendar.timeInMillis - offsetMinutes * 60_000L)
}

private val ISO_DATE_TIME = Regex(
    """(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:[.,](\d+))?(Z|z|([+-])(\d{2}):?(\d{2}))?"""
)
