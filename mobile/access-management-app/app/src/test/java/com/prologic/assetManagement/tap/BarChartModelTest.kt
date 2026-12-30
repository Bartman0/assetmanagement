package com.prologic.assetManagement.tap

import com.prologic.assetManagement.tap.data.DailyUsage
import com.prologic.assetManagement.tap.ui.buildChartModel
import com.prologic.assetManagement.tap.ui.chartDays
import com.prologic.assetManagement.tap.ui.labelIndices
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.*

class BarChartModelTest {

    private lateinit var originalZone: TimeZone

    @Before
    fun farFromUtc() {
        // Day boundaries are UTC whatever the device's zone is.
        originalZone = TimeZone.getDefault()
        TimeZone.setDefault(TimeZone.getTimeZone("Pacific/Kiritimati"))
    }

    @After
    fun restoreZone() {
        TimeZone.setDefault(originalZone)
    }

    @Test
    fun thirtyUtcDaysEndingToday() {
        val days = chartDays("2026-12-30")
        assertEquals(30, days.size)
        assertEquals("2026-12-01", days.first())
        assertEquals("2026-12-30", days.last())
        assertEquals(listOf("2026-02-27", "2026-02-28", "2026-03-01"), chartDays("2026-03-01", 3))
    }

    @Test
    fun barsAreScaledToTheHighestDay() {
        val chart = buildChartModel(
            listOf(
                DailyUsage("2026-12-28", 10, 200.0, true),
                DailyUsage("2026-12-29", 40, 800.0, true),
                DailyUsage("2026-12-30", 5, 100.0, false)
            ),
            lastDay = "2026-12-30"
        )
        assertEquals(30, chart.bars.size)
        assertEquals(800.0, chart.max, 0.0)
        assertTrue(chart.hasData)
        val byDate = chart.bars.associateBy { it.date }
        assertEquals(0.25f, byDate.getValue("2026-12-28").heightFraction, 1e-6f)
        assertEquals(1.0f, byDate.getValue("2026-12-29").heightFraction, 1e-6f)
        assertEquals(0.125f, byDate.getValue("2026-12-30").heightFraction, 1e-6f)
        assertFalse(byDate.getValue("2026-12-30").complete)
        assertTrue(byDate.getValue("2026-12-29").complete)
    }

    @Test
    fun daysWithoutDataHaveNoBar() {
        val chart = buildChartModel(listOf(DailyUsage("2026-12-30", 1, 20.0, true)), lastDay = "2026-12-30")
        val first = chart.bars.first()
        assertEquals("2026-12-01", first.date)
        assertNull(first.litres)
        assertEquals(0f, first.heightFraction, 0f)
        assertTrue(first.complete)
    }

    @Test
    fun daysOutsideTheWindowAreIgnored() {
        val chart = buildChartModel(
            listOf(DailyUsage("2026-11-01", 1, 9999.0, true), DailyUsage("2026-12-30", 1, 50.0, true)),
            lastDay = "2026-12-30"
        )
        assertEquals(50.0, chart.max, 0.0)
        assertEquals(1.0f, chart.bars.last().heightFraction, 0f)
    }

    @Test
    fun noDataOrOnlyZeros() {
        val empty = buildChartModel(emptyList(), lastDay = "2026-12-30")
        assertFalse(empty.hasData)
        assertEquals(0.0, empty.max, 0.0)
        assertTrue(empty.bars.all { it.heightFraction == 0f })

        val zeros = buildChartModel(listOf(DailyUsage("2026-12-30", 0, 0.0, true)), lastDay = "2026-12-30")
        assertTrue(zeros.hasData)
        assertEquals(0.0, zeros.max, 0.0)
        assertEquals(0f, zeros.bars.last().heightFraction, 0f)
    }

    @Test
    fun negativeLitresCountAsZero() {
        val chart = buildChartModel(
            listOf(DailyUsage("2026-12-29", 0, -5.0, true), DailyUsage("2026-12-30", 1, 10.0, true)),
            lastDay = "2026-12-30"
        )
        assertEquals(10.0, chart.max, 0.0)
        assertEquals(0f, chart.bars[28].heightFraction, 0f)
    }

    @Test
    fun aFewDayLabels() {
        assertEquals(listOf(0, 9, 19, 29), labelIndices(30))
        assertEquals(listOf(0), labelIndices(1))
        assertEquals(listOf(0, 1), labelIndices(2))
        assertEquals(emptyList<Int>(), labelIndices(0))

        val chart = buildChartModel(emptyList(), lastDay = "2026-12-30")
        val labels = chart.bars.mapNotNull { it.label }
        assertEquals(listOf("12-01", "12-10", "12-20", "12-30"), labels)

        val custom = buildChartModel(emptyList(), lastDay = "2026-12-30", labelCount = 2) { "x" }
        assertEquals(listOf("x", "x"), custom.bars.mapNotNull { it.label })
    }
}
