package com.prologic.assetManagement.tap.ui

import com.prologic.assetManagement.tap.data.DailyUsage
import com.prologic.assetManagement.util.getServerDateFormat
import com.prologic.assetManagement.util.parseServerDate
import java.util.*

/** Days in the detail chart. */
const val CHART_DAYS = 30

/** How many day labels the chart shows under its bars. */
const val CHART_LABELS = 4

/**
 * One bar. [heightFraction] is 0..1 of the chart height. [litres] is null for a day the server
 * has no data for (no bar). [complete] false means the day's data is not complete: the bar is
 * drawn hatched. [label] is set on the few bars that get a day label.
 */
data class ChartBar(
    val date: String,
    val litres: Double?,
    val heightFraction: Float,
    val complete: Boolean,
    val label: String?
)

data class ChartModel(val bars: List<ChartBar>, val max: Double) {
    val hasData: Boolean get() = bars.any { it.litres != null }
}

/** The indices of the bars that get a label: the first, the last and evenly in between. */
fun labelIndices(dayCount: Int, labelCount: Int = CHART_LABELS): List<Int> = when {
    dayCount <= 0 -> emptyList()
    dayCount == 1 || labelCount <= 1 -> listOf(0)
    else -> (0 until labelCount.coerceAtMost(dayCount))
        .map { it * (dayCount - 1) / (labelCount.coerceAtMost(dayCount) - 1) }
        .distinct()
}

/** The [dayCount] server dates ('yyyy-MM-dd', UTC) that end with [lastDay], oldest first. */
fun chartDays(lastDay: String, dayCount: Int = CHART_DAYS): List<String> {
    val calendar = Calendar.getInstance(TimeZone.getTimeZone("UTC"), Locale.US)
    calendar.time = parseServerDate(lastDay)
    calendar.add(Calendar.DAY_OF_MONTH, -(dayCount - 1))
    return (0 until dayCount).map {
        val day = calendar.time.getServerDateFormat()
        calendar.add(Calendar.DAY_OF_MONTH, 1)
        day
    }
}

/**
 * Scales the daily litres to bars: one bar per UTC day of the [dayCount] days ending with
 * [lastDay]. The highest day gets the full height; days outside the window are ignored.
 */
fun buildChartModel(
    days: List<DailyUsage>,
    lastDay: String,
    dayCount: Int = CHART_DAYS,
    labelCount: Int = CHART_LABELS,
    labelFormat: (Date) -> String = { it.getServerDateFormat().substring(5) }
): ChartModel {
    val byDate = days.associateBy { it.date }
    val window = chartDays(lastDay, dayCount)
    val inWindow = window.mapNotNull { byDate[it] }
    val max = inWindow.maxOfOrNull { it.litres.coerceAtLeast(0.0) } ?: 0.0
    val labelled = labelIndices(dayCount, labelCount).toSet()
    val bars = window.mapIndexed { index, date ->
        val day = byDate[date]
        val litres = day?.litres?.coerceAtLeast(0.0)
        ChartBar(
            date = date,
            litres = litres,
            heightFraction = if (litres == null || max <= 0.0) 0f else (litres / max).toFloat(),
            complete = day?.complete ?: true,
            label = if (index in labelled) labelFormat(parseServerDate(date)) else null
        )
    }
    return ChartModel(bars, max)
}
