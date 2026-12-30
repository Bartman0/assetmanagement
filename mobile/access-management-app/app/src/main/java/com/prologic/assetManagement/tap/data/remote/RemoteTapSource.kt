package com.prologic.assetManagement.tap.data.remote

import com.prologic.assetManagement.network.IoDispatcher
import com.prologic.assetManagement.network.ResponseWrapper
import com.prologic.assetManagement.network.safeApiCall
import com.prologic.assetManagement.tap.data.AlertResponse
import com.prologic.assetManagement.tap.data.DailyUsageResponse
import com.prologic.assetManagement.tap.data.DeviceResponse
import com.prologic.assetManagement.tap.data.ReadingPageResponse
import kotlinx.coroutines.CoroutineDispatcher
import javax.inject.Inject

class RemoteTapSource @Inject constructor(
    private val service: TapService,
    @IoDispatcher private val dispatcher: CoroutineDispatcher
) {
    suspend fun getDevices(): ResponseWrapper<List<DeviceResponse>> =
        safeApiCall(dispatcher) { service.getDevices() }

    suspend fun getDaily(deviceId: String, dateFrom: String?, dateTo: String?): ResponseWrapper<List<DailyUsageResponse>> =
        safeApiCall(dispatcher) { service.getDaily(deviceId, dateFrom, dateTo) }

    suspend fun getReadings(
        deviceId: String, name: String?, dateFrom: String?, dateTo: String?, page: Int?, pageSize: Int?
    ): ResponseWrapper<ReadingPageResponse> =
        safeApiCall(dispatcher) { service.getReadings(deviceId, name, dateFrom, dateTo, page, pageSize) }

    suspend fun getAlerts(open: Boolean?, deviceId: String?): ResponseWrapper<List<AlertResponse>> =
        safeApiCall(dispatcher) { service.getAlerts(open, deviceId) }
}
