package com.prologic.assetManagement.tap

import com.google.gson.Gson
import com.google.gson.GsonBuilder
import com.prologic.assetManagement.network.IsoDateDeserializer
import com.prologic.assetManagement.tap.data.AlertResponse
import com.prologic.assetManagement.tap.data.DailyUsageResponse
import com.prologic.assetManagement.tap.data.DeviceResponse
import com.prologic.assetManagement.tap.data.TapState
import com.prologic.assetManagement.tap.data.toDailyUsage
import com.prologic.assetManagement.tap.data.toTapAlert
import com.prologic.assetManagement.tap.data.toTapStatus
import com.prologic.assetManagement.tap.data.toTapUiModel
import com.prologic.assetManagement.util.parseIsoDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.*

/** JSON from the server → DTO → Room entity → UI model, with and without values. */
class TapMapperTest {

    // The same Gson setup as NetworkModule.
    private val gson: Gson = GsonBuilder().registerTypeAdapter(Date::class.java, IsoDateDeserializer()).create()

    private val fetchedAt = 1_767_081_600_000L // 2026-12-30T08:00:00Z

    @Test
    fun fullDeviceThroughToUiModel() {
        val json = """
            {"device_id": "0190f0aa-1111-7000-8000-000000000001", "name": "Tap 1, school", "label": "Tap 1, school",
             "status": "warning", "open_alerts": ["low_battery", "not_charging"],
             "last_seen_at": "2026-12-30T07:48:00.123456Z", "bat": 11.42, "solar": 0.0, "rssi": -71.0,
             "lat": 27.7, "lon": 85.3, "dispenses_today": 12, "litres_today": 240.0}
        """
        val device = gson.fromJson(json, DeviceResponse::class.java)
        val entity = device.toTapStatus(fetchedAt)
        assertEquals("0190f0aa-1111-7000-8000-000000000001", entity.deviceId)
        assertEquals("Tap 1, school", entity.name)
        assertEquals("warning", entity.status)
        assertEquals("low_battery,not_charging", entity.openAlerts)
        assertEquals(parseIsoDateTime("2026-12-30T07:48:00.123Z"), entity.lastSeenAt)
        assertEquals(11.42, entity.bat!!, 0.0)
        assertEquals(240.0, entity.litresToday!!, 0.0)
        assertEquals(12, entity.dispensesToday)
        assertEquals(fetchedAt, entity.fetchedAt)

        val ui = entity.toTapUiModel()
        assertEquals(TapState.WARNING, ui.state)
        assertEquals(listOf("low_battery", "not_charging"), ui.openAlerts)
        assertEquals(entity.lastSeenAt, ui.lastSeenAt)
        assertEquals(-71.0, ui.rssi!!, 0.0)
        assertEquals(0.0, ui.solar!!, 0.0)
        assertEquals(Date(fetchedAt), ui.fetchedAt)
    }

    @Test
    fun deviceWithoutValuesKeepsTheNulls() {
        val json = """
            {"device_id": "0190f0aa-2222-7000-8000-000000000002", "name": "Tap 0190f0aa", "label": "",
             "status": "silent", "open_alerts": [], "last_seen_at": null, "bat": null, "solar": null,
             "rssi": null, "lat": null, "lon": null, "dispenses_today": null, "litres_today": null}
        """
        val ui = gson.fromJson(json, DeviceResponse::class.java).toTapStatus(fetchedAt).toTapUiModel()
        assertEquals(TapState.SILENT, ui.state)
        assertEquals(emptyList<String>(), ui.openAlerts)
        assertNull(ui.lastSeenAt)
        assertNull(ui.bat)
        assertNull(ui.solar)
        assertNull(ui.rssi)
        assertNull(ui.dispensesToday)
        assertNull(ui.litresToday)
    }

    @Test
    fun missingFieldsGetDefaults() {
        val entity = gson.fromJson("""{"device_id": "0190f0aa-3333-7000-8000-000000000003"}""", DeviceResponse::class.java)
            .toTapStatus(fetchedAt)
        assertEquals("Tap 0190f0aa", entity.name)
        assertEquals("", entity.label)
        assertEquals("", entity.status)
        assertEquals("", entity.openAlerts)
        assertEquals(TapState.UNKNOWN, entity.toTapUiModel().state)
    }

    @Test
    fun nameFallsBackToLabel() {
        val entity = DeviceResponse(
            "0190f0aa-4444-7000-8000-000000000004", null, "Upper tap", "ok", null, null,
            null, null, null, null, null, null, null
        ).toTapStatus(fetchedAt)
        assertEquals("Upper tap", entity.name)
    }

    @Test
    fun dailyUsage() {
        val days = gson.fromJson(
            """[{"date": "2026-12-29", "dispenses": 40, "litres": 800.0, "complete": true, "counter_start": 1000, "counter_end": 1040},
                {"date": "2026-12-30", "dispenses": 3, "litres": 60.0, "complete": false, "counter_start": null, "counter_end": null},
                {"date": "2026-12-31", "dispenses": null, "litres": null, "complete": null}]""",
            Array<DailyUsageResponse>::class.java
        ).map { it.toDailyUsage() }
        assertEquals("2026-12-29", days[0].date)
        assertEquals(800.0, days[0].litres, 0.0)
        assertTrue(days[0].complete)
        assertFalse(days[1].complete)
        assertEquals(0, days[2].dispenses)
        assertEquals(0.0, days[2].litres, 0.0)
        assertFalse(days[2].complete)
    }

    @Test
    fun alerts() {
        val alerts = gson.fromJson(
            """[{"id": 7, "device_id": "0190f0aa-1111-7000-8000-000000000001", "device_name": "Tap 1",
                 "kind": "low_battery", "kind_label": "Low battery", "opened_at": "2026-12-30T06:00:00Z",
                 "resolved_at": null, "is_open": true, "notification": 12},
                {"id": 8, "device_id": "0190f0aa-1111-7000-8000-000000000001", "kind": "moved",
                 "kind_label": "", "opened_at": null, "resolved_at": "2026-12-30T07:00:00Z", "notification": null}]""",
            Array<AlertResponse>::class.java
        ).map { it.toTapAlert() }
        assertEquals("Low battery", alerts[0].kindLabel)
        assertEquals(parseIsoDateTime("2026-12-30T06:00:00Z"), alerts[0].openedAt)
        assertTrue(alerts[0].isOpen)
        assertEquals("moved", alerts[1].kindLabel)
        assertNull(alerts[1].openedAt)
        assertFalse(alerts[1].isOpen)
    }
}
