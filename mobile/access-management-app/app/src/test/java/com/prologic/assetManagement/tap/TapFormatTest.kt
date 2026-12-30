package com.prologic.assetManagement.tap

import com.prologic.assetManagement.tap.ui.LastSeen
import com.prologic.assetManagement.tap.ui.MISSING_VALUE
import com.prologic.assetManagement.tap.ui.formatCount
import com.prologic.assetManagement.tap.ui.formatDbm
import com.prologic.assetManagement.tap.ui.formatLitres
import com.prologic.assetManagement.tap.ui.formatUtcDateTime
import com.prologic.assetManagement.tap.ui.formatVolts
import com.prologic.assetManagement.tap.ui.lastSeen
import com.prologic.assetManagement.util.parseIsoDateTime
import org.junit.Assert.assertEquals
import org.junit.Test
import java.util.*

class TapFormatTest {

    private val now = parseIsoDateTime("2026-12-30T08:00:00Z")

    @Test
    fun missingValuesShowADash() {
        assertEquals(MISSING_VALUE, formatVolts(null, Locale.US))
        assertEquals(MISSING_VALUE, formatDbm(null, Locale.US))
        assertEquals(MISSING_VALUE, formatLitres(null, Locale.US))
        assertEquals(MISSING_VALUE, formatCount(null, Locale.US))
        assertEquals("—", MISSING_VALUE)
    }

    @Test
    fun valuesWithUnits() {
        assertEquals("12.60 V", formatVolts(12.6, Locale.US))
        assertEquals("-71 dBm", formatDbm(-71.4, Locale.US))
        assertEquals("1,235 L", formatLitres(1234.6, Locale.US))
        assertEquals("0 L", formatLitres(0.0, Locale.US))
        assertEquals("12", formatCount(12, Locale.US))
    }

    @Test
    fun lastSeenIsRelative() {
        assertEquals(LastSeen.Never, lastSeen(null, now))
        assertEquals(LastSeen.JustNow, lastSeen(parseIsoDateTime("2026-12-30T07:59:30Z"), now))
        assertEquals(LastSeen.JustNow, lastSeen(parseIsoDateTime("2026-12-30T08:02:00Z"), now)) // clock ahead
        assertEquals(LastSeen.MinutesAgo(12), lastSeen(parseIsoDateTime("2026-12-30T07:48:00Z"), now))
        assertEquals(LastSeen.HoursAgo(3), lastSeen(parseIsoDateTime("2026-12-30T04:30:00Z"), now))
        assertEquals(LastSeen.DaysAgo(2), lastSeen(parseIsoDateTime("2026-12-28T07:00:00Z"), now))
        assertEquals(LastSeen.At("2026-12-20 06:05 UTC"), lastSeen(parseIsoDateTime("2026-12-20T06:05:00Z"), now))
    }

    @Test
    fun utcDateTimeIgnoresTheDeviceZone() {
        val original = TimeZone.getDefault()
        try {
            TimeZone.setDefault(TimeZone.getTimeZone("Asia/Kathmandu"))
            assertEquals("2026-12-30 23:50 UTC", formatUtcDateTime(parseIsoDateTime("2026-12-30T23:50:00Z")))
        } finally {
            TimeZone.setDefault(original)
        }
    }
}
