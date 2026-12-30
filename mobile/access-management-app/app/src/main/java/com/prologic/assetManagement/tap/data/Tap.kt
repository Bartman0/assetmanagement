package com.prologic.assetManagement.tap.data

import androidx.room.Entity
import androidx.room.PrimaryKey
import com.google.gson.annotations.SerializedName
import java.util.*

/*
 * TokenTap taps (docs/plan-mqtt-ingestion.md, phase 6). The API is under telemetry/ (phase 4).
 * Dates are Gregorian and UTC.
 */

/** A tap in GET telemetry/devices/. Every value can be missing until the device has sent it. */
data class DeviceResponse(
    @SerializedName("device_id") val deviceId: String,
    @SerializedName("name") val name: String?,
    @SerializedName("label") val label: String?,
    @SerializedName("status") val status: String?,
    @SerializedName("open_alerts") val openAlerts: List<String>?,
    @SerializedName("last_seen_at") val lastSeenAt: Date?,
    @SerializedName("bat") val bat: Double?,
    @SerializedName("solar") val solar: Double?,
    @SerializedName("rssi") val rssi: Double?,
    @SerializedName("lat") val lat: Double?,
    @SerializedName("lon") val lon: Double?,
    @SerializedName("dispenses_today") val dispensesToday: Int?,
    @SerializedName("litres_today") val litresToday: Double?
)

/** One UTC day of GET telemetry/devices/{id}/daily/. Days without data are absent. */
data class DailyUsageResponse(
    @SerializedName("date") val date: String,
    @SerializedName("dispenses") val dispenses: Int?,
    @SerializedName("litres") val litres: Double?,
    @SerializedName("complete") val complete: Boolean?,
    @SerializedName("counter_start") val counterStart: Long?,
    @SerializedName("counter_end") val counterEnd: Long?
)

/** GET telemetry/devices/{id}/readings/, paginated. */
data class ReadingPageResponse(
    @SerializedName("count") val count: Int,
    @SerializedName("next") val next: String?,
    @SerializedName("previous") val previous: String?,
    @SerializedName("results") val results: List<ReadingResponse>
)

data class ReadingResponse(
    @SerializedName("event_at") val eventAt: Date?,
    @SerializedName("kind") val kind: String?,
    @SerializedName("name") val name: String?,
    @SerializedName("value") val value: Double?,
    @SerializedName("value_text") val valueText: String?,
    @SerializedName("event_at_source") val eventAtSource: String?,
    @SerializedName("delayed") val delayed: Boolean?
)

/** GET telemetry/alerts/. */
data class AlertResponse(
    @SerializedName("id") val id: Int,
    @SerializedName("device_id") val deviceId: String,
    @SerializedName("device_name") val deviceName: String?,
    @SerializedName("kind") val kind: String?,
    @SerializedName("kind_label") val kindLabel: String?,
    @SerializedName("opened_at") val openedAt: Date?,
    @SerializedName("resolved_at") val resolvedAt: Date?,
    @SerializedName("is_open") val isOpen: Boolean?,
    @SerializedName("notification") val notification: Int?
)

/**
 * The last device list, cached so the Taps tab works without a connection. The table is
 * created by [com.prologic.assetManagement.database.MIGRATION_3_4]; keep the two in step.
 * [openAlerts] holds the alert kinds joined by ','.
 */
@Entity(tableName = "TapStatus")
data class TapStatus(
    @PrimaryKey val deviceId: String,
    val name: String,
    val label: String,
    val status: String,
    val openAlerts: String,
    val lastSeenAt: Date?,
    val bat: Double?,
    val solar: Double?,
    val rssi: Double?,
    val lat: Double?,
    val lon: Double?,
    val dispensesToday: Int?,
    val litresToday: Double?,
    /** When this list was fetched from the server, epoch milliseconds. */
    val fetchedAt: Long
)

/** The status of a tap, as the server reports it. */
enum class TapState {
    OK, WARNING, SILENT, UNASSIGNED, UNKNOWN;

    companion object {
        /** "ok", "warning", "silent", "unassigned"; anything else (or nothing) is [UNKNOWN]. */
        fun from(value: String?): TapState = when (value?.trim()?.lowercase(Locale.ROOT)) {
            "ok" -> OK
            "warning" -> WARNING
            "silent" -> SILENT
            "unassigned" -> UNASSIGNED
            else -> UNKNOWN
        }
    }
}

/** A row in the tap list and the header of the detail screen. */
data class TapUiModel(
    val deviceId: String,
    val name: String,
    val state: TapState,
    val openAlerts: List<String>,
    val lastSeenAt: Date?,
    val bat: Double?,
    val solar: Double?,
    val rssi: Double?,
    val dispensesToday: Int?,
    val litresToday: Double?,
    val fetchedAt: Date
)

/** One day of the 30-day chart. */
data class DailyUsage(
    val date: String,
    val dispenses: Int,
    val litres: Double,
    val complete: Boolean
)

/** An open (or resolved) alert of a tap. */
data class TapAlert(
    val id: Int,
    val kind: String,
    val kindLabel: String,
    val openedAt: Date?,
    val isOpen: Boolean
)
