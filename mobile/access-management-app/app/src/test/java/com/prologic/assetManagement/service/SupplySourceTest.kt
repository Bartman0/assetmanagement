package com.prologic.assetManagement.service

import com.google.gson.Gson
import com.prologic.assetManagement.network.ApiError
import com.prologic.assetManagement.network.ResponseWrapper
import com.prologic.assetManagement.notification.data.Notification
import com.prologic.assetManagement.notification.data.isTapAlert
import com.prologic.assetManagement.service.data.WaterSupplyRecordResponse
import com.prologic.assetManagement.service.data.isMeasuredByTokenTap
import com.prologic.assetManagement.service.ui.supplyService.isMeasuredByTokenTap
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The fields phase 6 reads from existing endpoints: supply source and notification type. */
class SupplySourceTest {

    private val gson = Gson()

    @Test
    fun supplyMeasuredByTokenTap() {
        // What GET water-supply-record/{lang}/get/ returns (GetWaterSupplyRecordSerializers).
        val record = gson.fromJson(
            """{"id": 5, "total_supply": 3000.0, "is_daily": true, "source": "telemetry"}""",
            WaterSupplyRecordResponse::class.java
        )
        assertEquals("3000.0", record.totalSupply)
        assertNull(record.estimatedHouseholds)
        assertTrue(record.isMeasuredByTokenTap)
        assertTrue(ResponseWrapper.Success(record).isMeasuredByTokenTap())
    }

    @Test
    fun supplyEnteredByHand() {
        val manual = gson.fromJson(
            """{"id": 6, "total_supply": 5.0, "is_daily": true, "source": "manual"}""",
            WaterSupplyRecordResponse::class.java
        )
        assertFalse(manual.isMeasuredByTokenTap)
        // The create response has no source.
        val created = gson.fromJson("""{"id": 6, "total_supply": 5.0, "is_daily": true}""", WaterSupplyRecordResponse::class.java)
        assertNull(created.source)
        assertFalse(created.isMeasuredByTokenTap)
        val notFound: ResponseWrapper<WaterSupplyRecordResponse> = ResponseWrapper.GenericError(ApiError("Not found.", 404))
        assertFalse(notFound.isMeasuredByTokenTap())
    }

    @Test
    fun notificationType() {
        val tapAlert = gson.fromJson(
            """{"id": "1", "title": "Tap alert", "message": "Low battery", "water_scheme": 3, "notf_type": "tap_alert"}""",
            Notification::class.java
        )
        assertEquals("tap_alert", tapAlert.notfType)
        assertTrue(tapAlert.isTapAlert)
        val cashbook = gson.fromJson("""{"id": "2", "notf_type": "cashbook"}""", Notification::class.java)
        assertFalse(cashbook.isTapAlert)
        val old = gson.fromJson("""{"id": "3"}""", Notification::class.java)
        assertNull(old.notfType)
        assertFalse(old.isTapAlert)
    }
}
