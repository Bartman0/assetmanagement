package com.prologic.assetManagement.tap.data

import com.prologic.assetManagement.network.IoDispatcher
import com.prologic.assetManagement.network.ResponseWrapper
import com.prologic.assetManagement.tap.data.local.TapStatusDao
import com.prologic.assetManagement.tap.data.remote.RemoteTapSource
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.withContext
import javax.inject.Inject

interface ITapRepository {
    /** The cached taps; updated by [refreshTaps]. Works without a connection. */
    fun getTaps(): Flow<List<TapUiModel>>

    /** One cached tap, or null if it is not in the last list. */
    fun getTap(deviceId: String): Flow<TapUiModel?>

    /** Fetches the device list and, on success, replaces the cache with it. */
    suspend fun refreshTaps(): ResponseWrapper<List<TapUiModel>>

    /** Litres per UTC day; days without data are absent. Null dates mean the server's default (30 days). */
    suspend fun getDailyUsage(deviceId: String, dateFrom: String?, dateTo: String?): ResponseWrapper<List<DailyUsage>>

    suspend fun getOpenAlerts(deviceId: String): ResponseWrapper<List<TapAlert>>

    suspend fun getReadings(
        deviceId: String, name: String?, dateFrom: String?, dateTo: String?, page: Int?, pageSize: Int?
    ): ResponseWrapper<ReadingPageResponse>
}

class TapRepository @Inject constructor(
    private val remoteTapSource: RemoteTapSource,
    private val tapStatusDao: TapStatusDao,
    @IoDispatcher private val ioDispatcher: CoroutineDispatcher
) : ITapRepository {

    override fun getTaps(): Flow<List<TapUiModel>> =
        tapStatusDao.getTaps().map { taps -> taps.map { it.toTapUiModel() } }

    override fun getTap(deviceId: String): Flow<TapUiModel?> =
        tapStatusDao.getTap(deviceId).map { it?.toTapUiModel() }

    override suspend fun refreshTaps(): ResponseWrapper<List<TapUiModel>> =
        remoteTapSource.getDevices().mapSuccess { devices ->
            val fetchedAt = System.currentTimeMillis()
            val taps = devices.map { it.toTapStatus(fetchedAt) }
            withContext(ioDispatcher) { tapStatusDao.replaceTaps(taps) }
            taps.map { it.toTapUiModel() }
        }

    override suspend fun getDailyUsage(deviceId: String, dateFrom: String?, dateTo: String?): ResponseWrapper<List<DailyUsage>> =
        remoteTapSource.getDaily(deviceId, dateFrom, dateTo).mapSuccess { days -> days.map { it.toDailyUsage() } }

    override suspend fun getOpenAlerts(deviceId: String): ResponseWrapper<List<TapAlert>> =
        remoteTapSource.getAlerts(open = true, deviceId = deviceId).mapSuccess { alerts -> alerts.map { it.toTapAlert() } }

    override suspend fun getReadings(
        deviceId: String, name: String?, dateFrom: String?, dateTo: String?, page: Int?, pageSize: Int?
    ): ResponseWrapper<ReadingPageResponse> =
        remoteTapSource.getReadings(deviceId, name, dateFrom, dateTo, page, pageSize)
}

/** Maps the value of a success; errors pass through unchanged. */
private inline fun <T, R> ResponseWrapper<T>.mapSuccess(transform: (T) -> R): ResponseWrapper<R> =
    when (this) {
        is ResponseWrapper.Success -> ResponseWrapper.Success(transform(value))
        is ResponseWrapper.GenericError -> this
        is ResponseWrapper.NetworkError -> ResponseWrapper.NetworkError
        is ResponseWrapper.NoConnectionError -> ResponseWrapper.NoConnectionError
    }
