package com.prologic.assetManagement.tap.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.widget.TextViewCompat
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import com.prologic.assetManagement.R
import com.prologic.assetManagement.databinding.FragmentTapDetailBinding
import com.prologic.assetManagement.tap.data.DailyUsage
import com.prologic.assetManagement.tap.data.TapAlert
import com.prologic.assetManagement.tap.data.TapUiModel
import com.prologic.assetManagement.util.hide
import com.prologic.assetManagement.util.show
import dagger.hilt.android.AndroidEntryPoint
import java.util.*

/** One tap: latest values, open alerts and litres per day over the last 30 days. */
@AndroidEntryPoint
class TapDetailFragment : Fragment() {

    private val viewModel: TapDetailViewModel by viewModels()
    private var _binding: FragmentTapDetailBinding? = null
    private val binding get() = _binding!!

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        _binding = FragmentTapDetailBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        binding.btnRefreshTap.setOnClickListener { viewModel.refresh() }
        viewModel.tap.observe(viewLifecycleOwner) { showTap(it) }
        viewModel.daily.observe(viewLifecycleOwner) { showDaily(it) }
        viewModel.alerts.observe(viewLifecycleOwner) { showAlerts(it) }
    }

    private fun showTap(tap: TapUiModel?) {
        if (tap == null) {
            binding.groupTapValues.hide()
            binding.tvTapNotCached.show()
            return
        }
        binding.tvTapNotCached.hide()
        binding.groupTapValues.show()
        val locale = Locale.getDefault()
        binding.tvTapDetailName.text = tap.name
        binding.chipTapDetailStatus.showTapState(tap.state)
        binding.tvTapDetailLastSeen.text =
            getString(R.string.tap_last_seen, lastSeen(tap.lastSeenAt, Date()).toText(requireContext()))
        binding.tvTapDetailBattery.text = formatVolts(tap.bat, locale)
        binding.tvTapDetailSolar.text = formatVolts(tap.solar, locale)
        binding.tvTapDetailSignal.text = formatDbm(tap.rssi, locale)
        binding.tvTapDetailLitres.text = formatLitres(tap.litresToday, locale)
        binding.tvTapDetailDispenses.text = formatCount(tap.dispensesToday, locale)
        binding.tvTapDetailFetchedAt.text = getString(R.string.tap_list_cached_at, formatUtcDateTime(tap.fetchedAt))
    }

    private fun showDaily(state: Loadable<List<DailyUsage>>) {
        val locale = Locale.getDefault()
        when (state) {
            Loadable.Loading -> {
                binding.pbTapDaily.show()
                binding.tvTapDailyStatus.hide()
            }
            is Loadable.Loaded -> {
                binding.pbTapDaily.hide()
                binding.tvTapDailyStatus.hide()
                val chart = buildChartModel(state.value, viewModel.lastDay) { formatUtcDayLabel(it, locale) }
                binding.chartTapDaily.setChart(
                    chart,
                    maxLabel = getString(R.string.tap_chart_max, formatLitres(chart.max, locale)),
                    legendText = getString(R.string.tap_chart_incomplete_legend),
                    emptyText = getString(R.string.tap_chart_empty)
                )
                val total = chart.bars.sumOf { it.litres ?: 0.0 }
                binding.chartTapDaily.contentDescription = getString(
                    R.string.tap_chart_description, formatLitres(total, locale), formatLitres(chart.max, locale)
                )
            }
            Loadable.Offline -> showDailyMessage(getString(R.string.tap_offline_section))
            is Loadable.Failed -> showDailyMessage(state.message ?: getString(R.string.error_something_went_wrong))
        }
    }

    private fun showDailyMessage(message: String) {
        binding.pbTapDaily.hide()
        binding.tvTapDailyStatus.text = message
        binding.tvTapDailyStatus.show()
    }

    private fun showAlerts(state: Loadable<List<TapAlert>>) {
        binding.llTapAlerts.removeAllViews()
        when (state) {
            Loadable.Loading -> binding.pbTapAlerts.show()
            is Loadable.Loaded -> {
                binding.pbTapAlerts.hide()
                if (state.value.isEmpty()) {
                    addAlertLine(getString(R.string.tap_alerts_none), withIcon = false)
                } else {
                    state.value.forEach { alert ->
                        val since = alert.openedAt?.let { " · " + getString(R.string.tap_alert_since, formatUtcDateTime(it)) } ?: ""
                        addAlertLine(alert.kindLabel + since, withIcon = true)
                    }
                }
            }
            Loadable.Offline -> {
                binding.pbTapAlerts.hide()
                addAlertLine(getString(R.string.tap_offline_section), withIcon = false)
            }
            is Loadable.Failed -> {
                binding.pbTapAlerts.hide()
                addAlertLine(state.message ?: getString(R.string.error_something_went_wrong), withIcon = false)
            }
        }
    }

    private fun addAlertLine(text: String, withIcon: Boolean) {
        val line = TextView(requireContext()).apply {
            this.text = text
            val padding = resources.getDimensionPixelSize(R.dimen.view_padding_small)
            setPadding(0, padding / 2, 0, padding / 2)
            if (withIcon) {
                compoundDrawablePadding = padding
                setCompoundDrawablesWithIntrinsicBounds(
                    ContextCompat.getDrawable(context, R.drawable.ic_tap_status_warning), null, null, null
                )
            }
        }
        TextViewCompat.setTextAppearance(line, R.style.TextAppearance_Body2)
        binding.llTapAlerts.addView(line)
    }

    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}
