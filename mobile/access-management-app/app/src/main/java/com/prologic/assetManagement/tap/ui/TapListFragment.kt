package com.prologic.assetManagement.tap.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.navigation.fragment.findNavController
import com.prologic.assetManagement.R
import com.prologic.assetManagement.databinding.FragmentTapListBinding
import com.prologic.assetManagement.tap.data.TapUiModel
import com.prologic.assetManagement.util.hide
import com.prologic.assetManagement.util.show
import dagger.hilt.android.AndroidEntryPoint

/** The Taps tab: one row per TokenTap tap of the scheme. Works offline from the cached list. */
@AndroidEntryPoint
class TapListFragment : Fragment() {

    private val viewModel: TapListViewModel by viewModels()
    private var _binding: FragmentTapListBinding? = null
    private val binding get() = _binding!!

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentTapListBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val adapter = TapAdapter { tap ->
            findNavController().navigate(
                TapListFragmentDirections.actionShowTapDetail(tap.deviceId, tap.name)
            )
        }
        binding.rvTaps.adapter = adapter
        binding.btnRefreshTaps.setOnClickListener { viewModel.refresh() }

        viewModel.taps.observe(viewLifecycleOwner) { taps ->
            adapter.submitList(taps)
            render(taps, viewModel.refreshState.value)
        }
        viewModel.refreshState.observe(viewLifecycleOwner) { state ->
            render(viewModel.taps.value, state)
        }
    }

    private fun render(taps: List<TapUiModel>?, state: RefreshState?) {
        val loading = state == RefreshState.Loading
        if (loading) binding.pbTaps.show() else binding.pbTaps.hide()
        binding.btnRefreshTaps.isEnabled = !loading

        val hasTaps = !taps.isNullOrEmpty()
        if (!hasTaps && !loading && state != null) {
            binding.tvTapsEmpty.text = getString(
                if (state == RefreshState.Done) R.string.tap_list_empty else R.string.tap_list_empty_offline
            )
            binding.tvTapsEmpty.show()
        } else {
            binding.tvTapsEmpty.hide()
        }

        val fetchedAt = taps?.firstOrNull()?.fetchedAt
        val message = when (state) {
            RefreshState.Offline -> getString(R.string.tap_list_offline) +
                (fetchedAt?.let { " " + getString(R.string.tap_list_cached_at, formatUtcDateTime(it)) } ?: "")
            is RefreshState.Failed -> (state.message ?: getString(R.string.error_something_went_wrong)) +
                (fetchedAt?.let { " " + getString(R.string.tap_list_cached_at, formatUtcDateTime(it)) } ?: "")
            else -> null
        }
        if (message != null) {
            binding.tvTapsStatus.text = message
            binding.tvTapsStatus.show()
        } else {
            binding.tvTapsStatus.hide()
        }
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}
