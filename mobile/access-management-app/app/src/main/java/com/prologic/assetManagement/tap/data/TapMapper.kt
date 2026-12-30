package com.prologic.assetManagement.tap.data

import java.util.*

private const val ALERT_SEPARATOR = ","

/** The name to show: the server's name, else the label, else the start of the device ID. */
private fun DeviceResponse.displayName(): String =
    name?.takeIf { it.isNotBlank() }
        ?: label?.takeIf { it.isNotBlank() }
        ?: "Tap " + deviceId.take(8)

fun DeviceResponse.toTapStatus(fetchedAt: Long) = TapStatus(
    deviceId = deviceId,
    name = displayName(),
    label = label ?: "",
    status = status ?: "",
    openAlerts = openAlerts.orEmpty().filter { it.isNotBlank() }.joinToString(ALERT_SEPARATOR),
    lastSeenAt = lastSeenAt,
    bat = bat,
    solar = solar,
    rssi = rssi,
    lat = lat,
    lon = lon,
    dispensesToday = dispensesToday,
    litresToday = litresToday,
    fetchedAt = fetchedAt
)

fun TapStatus.toTapUiModel() = TapUiModel(
    deviceId = deviceId,
    name = name,
    state = TapState.from(status),
    openAlerts = if (openAlerts.isEmpty()) emptyList() else openAlerts.split(ALERT_SEPARATOR),
    lastSeenAt = lastSeenAt,
    bat = bat,
    solar = solar,
    rssi = rssi,
    dispensesToday = dispensesToday,
    litresToday = litresToday,
    fetchedAt = Date(fetchedAt)
)

/** A day with no litres counts as 0; a day the server doesn't call complete is incomplete. */
fun DailyUsageResponse.toDailyUsage() = DailyUsage(
    date = date,
    dispenses = dispenses ?: 0,
    litres = litres ?: 0.0,
    complete = complete ?: false
)

fun AlertResponse.toTapAlert() = TapAlert(
    id = id,
    kind = kind ?: "",
    kindLabel = kindLabel?.takeIf { it.isNotBlank() } ?: kind ?: "",
    openedAt = openedAt,
    isOpen = isOpen ?: (resolvedAt == null)
)
