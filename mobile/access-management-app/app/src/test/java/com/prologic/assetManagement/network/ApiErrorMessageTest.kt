package com.prologic.assetManagement.network

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ApiErrorMessageTest {

    @Test
    fun refusedTelemetryDayIsShownInFull() {
        // The server's NON_FIELD_ERRORS_KEY is "error", and DRF sends a list.
        val body = """{"error": ["The supply on 2026-12-30 is measured by TokenTap and can't be changed by hand."]}"""
        assertEquals(
            "The supply on 2026-12-30 is measured by TokenTap and can't be changed by hand.",
            apiErrorMessage(body)
        )
    }

    @Test
    fun knownKeysFirst() {
        assertEquals("Not found.", apiErrorMessage("""{"detail": "Not found."}"""))
        assertEquals("Wrong PIN", apiErrorMessage("""{"message": "Wrong PIN", "code": "x"}"""))
        assertEquals("maintenance_date Too early", apiErrorMessage("""{"maintenance_date": ["Too early"]}"""))
    }

    @Test
    fun otherFieldsNamedWithTheirMessage() {
        assertEquals("date_from: must not be after date_to", apiErrorMessage("""{"date_from": "must not be after date_to"}"""))
        assertEquals("total_supply: A valid number is required.", apiErrorMessage("""{"total_supply": ["A valid number is required."]}"""))
    }

    @Test
    fun nothingUsable() {
        assertNull(apiErrorMessage(null))
        assertNull(apiErrorMessage(""))
        assertNull(apiErrorMessage("{}"))
        assertNull(apiErrorMessage("""{"x": {"y": 1}}"""))
        assertNull(apiErrorMessage("<html"))
    }
}
