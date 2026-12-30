package com.prologic.assetManagement.util

import com.google.gson.GsonBuilder
import com.google.gson.JsonParseException
import com.prologic.assetManagement.network.IsoDateDeserializer
import com.prologic.assetManagement.notification.data.Notification
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test
import java.util.*

/**
 * DateUtil must give the same answers whatever the device's time zone is: calendar days are
 * Gregorian and UTC-based. Every check runs under several default time zones.
 */
class DateUtilTest {

    private lateinit var originalZone: TimeZone

    @Before
    fun saveZone() {
        originalZone = TimeZone.getDefault()
    }

    @After
    fun restoreZone() {
        TimeZone.setDefault(originalZone)
    }

    private val zones = listOf("UTC", "Asia/Kathmandu", "America/Los_Angeles", "Pacific/Kiritimati")

    private fun inEveryZone(block: () -> Unit) {
        for (zone in zones) {
            TimeZone.setDefault(TimeZone.getTimeZone(zone))
            block()
        }
    }

    /** A moment given as UTC fields; month is 1..12. */
    private fun utc(year: Int, month: Int, day: Int, hour: Int = 0, minute: Int = 0): Date =
        Calendar.getInstance(TimeZone.getTimeZone("UTC")).apply {
            clear()
            set(year, month - 1, day, hour, minute, 0)
        }.time

    @Test
    fun serverDate_isTheUtcDate() = inEveryZone {
        // 23:30 UTC is already the next day in Kathmandu and still the same day in Los Angeles.
        assertEquals("2026-12-30", utc(2026, 12, 30, 23, 30).getServerDateFormat())
        assertEquals("2026-12-30", utc(2026, 12, 30, 0, 10).getServerDateFormat())
        assertEquals("2027-01-05", utc(2027, 1, 5).getServerDateFormat())
    }

    @Test
    fun serverDate_hasAsciiDigitsEvenWithANepaliDefaultLocale() {
        val originalLocale = Locale.getDefault()
        try {
            Locale.setDefault(Locale("ne", "NP"))
            assertEquals("2026-03-07", utc(2026, 3, 7).getServerDateFormat())
            assertEquals("03", utc(2026, 3, 7).getMonthOnly())
            assertEquals("2026", utc(2026, 3, 7).yearOnly())
        } finally {
            Locale.setDefault(originalLocale)
        }
    }

    @Test
    fun parseServerDate_givesUtcMidnight() = inEveryZone {
        assertEquals(utc(2026, 2, 28), parseServerDate("2026-02-28"))
        assertEquals("2026-02-28", parseServerDate("2026-02-28").getServerDateFormat())
    }

    @Test
    fun yearAndMonth_areUtc() = inEveryZone {
        val newYearUtc = utc(2027, 1, 1, 0, 30)
        assertEquals("01", newYearUtc.getMonthOnly())
        assertEquals("2027", newYearUtc.yearOnly())
        assertEquals("01", getCurrentMonthOnly(newYearUtc))
        assertEquals("2027", getCurrentYearOnly(newYearUtc))

        val lastMinuteUtc = utc(2026, 12, 31, 23, 59)
        assertEquals("12", lastMinuteUtc.getMonthOnly())
        assertEquals("2026", lastMinuteUtc.yearOnly())
    }

    @Test
    fun getDateFromYearAndMonth_isTheFirstOfThatMonth() = inEveryZone {
        // The month is 1-based: "01" is January (it used to give February).
        assertEquals(utc(2026, 1, 1), getDateFromYearAndMonth("2026", "01"))
        assertEquals(utc(2026, 12, 1), getDateFromYearAndMonth("2026", "12"))
        assertEquals("2026-12-01", getDateFromYearAndMonth("2026", "12").getServerDateFormat())
    }

    @Test
    fun monthNavigation_crossesTheYearEnd() = inEveryZone {
        val december = utc(2026, 12, 30, 22, 0)
        val next = december.monthStartPlus(1)
        assertEquals(utc(2027, 1, 1), next)
        assertEquals("2027", next.yearOnly())
        assertEquals("01", next.getMonthOnly())

        val back = next.monthStartPlus(-1)
        assertEquals(utc(2026, 12, 1), back)
        assertEquals("12", back.getMonthOnly())

        assertEquals(utc(2026, 12, 1), utc(2027, 1, 31).monthStartPlus(-1))
        assertEquals(utc(2027, 2, 1), utc(2027, 1, 31).monthStartPlus(1))
        assertEquals(utc(2026, 12, 1), december.monthStartPlus(0))
    }

    @Test
    fun weekRange_isSundayToSaturdayAsServerDates() = inEveryZone {
        // 2026-12-30 is a Wednesday.
        assertEquals(
            listOf(
                "2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30",
                "2026-12-31", "2027-01-01", "2027-01-02"
            ),
            utc(2026, 12, 30, 23, 0).getCurrentWeekRange()
        )
        // A Sunday starts its own week; dates are zero-padded.
        assertEquals("2026-03-01", utc(2026, 3, 1).getCurrentWeekRange().first())
        assertEquals("2026-03-07", utc(2026, 3, 1).getCurrentWeekRange().last())
    }

    @Test
    fun weekNavigation_stepsWholeWeeks() = inEveryZone {
        val wednesday = utc(2026, 12, 30, 12, 0)
        assertEquals(utc(2026, 12, 27), wednesday.weekStartPlus(0))
        assertEquals(utc(2027, 1, 3), wednesday.weekStartPlus(1))
        assertEquals(utc(2026, 12, 20), wednesday.weekStartPlus(-1))
    }

    @Test
    fun pickerMillis_areFormattedInUtc() = inEveryZone {
        // MaterialDatePicker reports the picked day as UTC midnight.
        val millis = utc(2026, 12, 30).time
        assertEquals("2026-12-30", utcMillisToServerDate(millis))
        assertEquals("2027-01-01", utcMillisToServerDate(utc(2027, 1, 1).time))
    }

    @Test
    fun monthNames_areGregorianInTheUiLanguage() {
        assertEquals("January", getMonthNameFromMonth(1, Locale.ENGLISH))
        assertEquals("December", getMonthNameFromMonth(12, Locale.ENGLISH))
        assertEquals("जनवरी", getMonthNameFromMonth(1, Locale("ne")))
        assertNotEquals("December", getMonthNameFromMonth(12, Locale("ne")))
    }

    @Test
    fun monthAndYear_usesTheUtcMonth() = inEveryZone {
        assertEquals("January, 2027", getMonthAndYear(utc(2027, 1, 1, 0, 30), Locale.ENGLISH))
        assertEquals("December, 2026", getMonthAndYear(utc(2026, 12, 31, 23, 30), Locale.ENGLISH))
    }

    @Test
    fun isoDateTime_withMicrosecondsAndZ() = inEveryZone {
        val parsed = parseIsoDateTime("2026-12-30T08:15:00.123456Z")
        assertEquals(utc(2026, 12, 30, 8, 15).time + 123, parsed.time)
        assertEquals("2026-12-30", parsed.getServerDateFormat())
    }

    @Test
    fun isoDateTime_withoutFraction() = inEveryZone {
        assertEquals(utc(2026, 12, 30, 8, 15), parseIsoDateTime("2026-12-30T08:15:00Z"))
        // No offset: taken as UTC.
        assertEquals(utc(2026, 12, 30, 8, 15), parseIsoDateTime("2026-12-30T08:15:00"))
        assertEquals(utc(2026, 12, 30, 8, 15).time + 500, parseIsoDateTime("2026-12-30T08:15:00.5Z").time)
    }

    @Test
    fun isoDateTime_withOffsets() = inEveryZone {
        // 02:00 in Kathmandu (+05:45) is 20:15 UTC on the day before.
        val kathmandu = parseIsoDateTime("2026-12-31T02:00:00+05:45")
        assertEquals(utc(2026, 12, 30, 20, 15), kathmandu)
        assertEquals("2026-12-30", kathmandu.getServerDateFormat())

        assertEquals(utc(2026, 12, 31, 3, 0), parseIsoDateTime("2026-12-30T19:00:00.000-08:00"))
        assertEquals(utc(2026, 12, 30, 20, 15), parseIsoDateTime("2026-12-31T02:00:00+0545"))
    }

    @Test(expected = IllegalArgumentException::class)
    fun isoDateTime_rejectsGarbage() {
        parseIsoDateTime("30/12/2026")
    }

    @Test
    fun notificationCreatedDate_isParsedByGsonAsUtc() = inEveryZone {
        val gson = GsonBuilder().registerTypeAdapter(Date::class.java, IsoDateDeserializer()).create()
        val json = """{"id":"1","created_date":"2026-12-30T23:45:10.654321Z","title":"Service",
            |"title_np":"सेवा","message":"m","message_np":"m","water_scheme":3}""".trimMargin()
        val notification = gson.fromJson(json, Notification::class.java)
        assertEquals(utc(2026, 12, 30, 23, 45).time + 10_654, notification.date.time)
        assertEquals("2026-12-30", notification.date.getServerDateFormat())

        val noDate = gson.fromJson("""{"id":"2","created_date":null}""", Notification::class.java)
        assertNull(noDate.date)
    }

    @Test(expected = JsonParseException::class)
    fun notificationCreatedDate_badValueIsAParseError() {
        val gson = GsonBuilder().registerTypeAdapter(Date::class.java, IsoDateDeserializer()).create()
        gson.fromJson("""{"id":"1","created_date":"yesterday"}""", Notification::class.java)
    }
}
