package com.prologic.assetManagement.tap.ui

import androidx.lifecycle.LiveData
import androidx.lifecycle.MutableLiveData
import androidx.lifecycle.ViewModel
import androidx.lifecycle.asLiveData
import androidx.lifecycle.viewModelScope
import com.prologic.assetManagement.network.ResponseWrapper
import com.prologic.assetManagement.tap.data.ITapRepository
import com.prologic.assetManagement.tap.data.TapUiModel
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.launch
import javax.inject.Inject

/** The outcome of the last attempt to fetch the list. */
sealed class RefreshState {
    object Loading : RefreshState()
    object Done : RefreshState()
    /** No connection: the list shown is the cached one. */
    object Offline : RefreshState()
    data class Failed(val message: String?) : RefreshState()
}

fun <T> ResponseWrapper<T>.toRefreshState(): RefreshState = when (this) {
    is ResponseWrapper.Success -> RefreshState.Done
    is ResponseWrapper.NoConnectionError, is ResponseWrapper.NetworkError -> RefreshState.Offline
    is ResponseWrapper.GenericError -> RefreshState.Failed(error?.message)
}

@HiltViewModel
class TapListViewModel @Inject constructor(private val repository: ITapRepository) : ViewModel() {

    /** The cached taps; the cache is replaced whenever a refresh succeeds. */
    val taps: LiveData<List<TapUiModel>> = repository.getTaps().asLiveData()

    private val _refreshState = MutableLiveData<RefreshState>()
    val refreshState: LiveData<RefreshState> = _refreshState

    init {
        refresh()
    }

    fun refresh() {
        if (_refreshState.value == RefreshState.Loading) return
        _refreshState.value = RefreshState.Loading
        viewModelScope.launch {
            _refreshState.value = repository.refreshTaps().toRefreshState()
        }
    }
}
