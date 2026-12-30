package com.prologic.assetManagement.tap.data.remote

import com.prologic.assetManagement.tap.data.AlertResponse
import com.prologic.assetManagement.tap.data.DailyUsageResponse
import com.prologic.assetManagement.tap.data.DeviceResponse
import com.prologic.assetManagement.tap.data.ReadingPageResponse
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query

/** The TokenTap read API (docs/plan-mqtt-ingestion.md, phase 4). Dates are 'yyyy-MM-dd', UTC. */
interface TapService {

    /** The taps of the caretaker's scheme; not paginated. */
    @GET("telemetry/devices/")
    suspend fun getDevices(): List<DeviceResponse>

    /** Litres per UTC day, oldest first; the server defaults to the last 30 days. */
    @GET("telemetry/devices/{device_id}/daily/")
    suspend fun getDaily(
        @Path("device_id") deviceId: String,
        @Query("date_from") dateFrom: String?,
        @Query("date_to") dateTo: String?
    ): List<DailyUsageResponse>

    /** Raw readings of one value, e.g. name=bat; paginated. */
    @GET("telemetry/devices/{device_id}/readings/")
    suspend fun getReadings(
        @Path("device_id") deviceId: String,
        @Query("name") name: String?,
        @Query("date_from") dateFrom: String?,
        @Query("date_to") dateTo: String?,
        @Query("page") page: Int?,
        @Query("page_size") pageSize: Int?
    ): ReadingPageResponse

    @GET("telemetry/alerts/")
    suspend fun getAlerts(
        @Query("open") open: Boolean?,
        @Query("device_id") deviceId: String?
    ): List<AlertResponse>
}
