package com.prologic.assetManagement.tap.ui

import androidx.lifecycle.LiveData
import androidx.lifecycle.MutableLiveData
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.asLiveData
import androidx.lifecycle.viewModelScope
import com.prologic.assetManagement.network.ResponseWrapper
import com.prologic.assetManagement.tap.data.DailyUsage
import com.prologic.assetManagement.tap.data.ITapRepository
import com.prologic.assetManagement.tap.data.TapAlert
import com.prologic.assetManagement.tap.data.TapUiModel
import com.prologic.assetManagement.util.getServerDateFormat
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.launch
import java.util.*
import javax.inject.Inject

/** What a part of the detail screen that needs the server shows. */
sealed class Loadable<out T> {
    object Loading : Loadable<Nothing>()
    data class Loaded<T>(val value: T) : Loadable<T>()
    object Offline : Loadable<Nothing>()
    data class Failed(val message: String?) : Loadable<Nothing>()
}

fun <T> ResponseWrapper<T>.toLoadable(): Loadable<T> = when (this) {
    is ResponseWrapper.Success -> Loadable.Loaded(value)
    is ResponseWrapper.NoConnectionError, is ResponseWrapper.NetworkError -> Loadable.Offline
    is ResponseWrapper.GenericError -> Loadable.Failed(error?.message)
}

@HiltViewModel
class TapDetailViewModel @Inject constructor(
    private val repository: ITapRepository,
    savedStateHandle: SavedStateHandle
) : ViewModel() {

    val deviceId: String = savedStateHandle.get<String>("deviceId") ?: ""

    /** The latest values, from the cached device list. */
    val tap: LiveData<TapUiModel?> = repository.getTap(deviceId).asLiveData()

    /** The last day of the chart: today, UTC. */
    var lastDay: String = Date().getServerDateFormat()
        private set

    private val _daily = MutableLiveData<Loadable<List<DailyUsage>>>()
    val daily: LiveData<Loadable<List<DailyUsage>>> = _daily

    private val _alerts = MutableLiveData<Loadable<List<TapAlert>>>()
    val alerts: LiveData<Loadable<List<TapAlert>>> = _alerts

    init {
        refresh()
    }

    fun refresh() {
        lastDay = Date().getServerDateFormat()
        val firstDay = chartDays(lastDay).first()
        _daily.value = Loadable.Loading
        _alerts.value = Loadable.Loading
        viewModelScope.launch {
            _daily.value = repository.getDailyUsage(deviceId, firstDay, lastDay).toLoadable()
        }
        viewModelScope.launch {
            _alerts.value = repository.getOpenAlerts(deviceId).toLoadable()
        }
        viewModelScope.launch {
            // Also refresh the latest values; the cached tap updates through [tap].
            repository.refreshTaps()
        }
    }
}
