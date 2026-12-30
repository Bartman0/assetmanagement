package com.prologic.assetManagement.tap.ui

import android.view.LayoutInflater
import android.view.ViewGroup
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.prologic.assetManagement.R
import com.prologic.assetManagement.databinding.ItemTapBinding
import com.prologic.assetManagement.tap.data.TapUiModel
import java.util.*

class TapAdapter(private val onClick: (TapUiModel) -> Unit) :
    ListAdapter<TapUiModel, TapAdapter.TapViewHolder>(object : DiffUtil.ItemCallback<TapUiModel>() {
        override fun areItemsTheSame(oldItem: TapUiModel, newItem: TapUiModel) = oldItem.deviceId == newItem.deviceId
        override fun areContentsTheSame(oldItem: TapUiModel, newItem: TapUiModel) = oldItem == newItem
    }) {

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int) =
        TapViewHolder(ItemTapBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: TapViewHolder, position: Int) {
        holder.bind(getItem(position), onClick)
    }

    class TapViewHolder(private val binding: ItemTapBinding) : RecyclerView.ViewHolder(binding.root) {
        fun bind(tap: TapUiModel, onClick: (TapUiModel) -> Unit) {
            val context = binding.root.context
            val locale = Locale.getDefault()
            binding.tvTapName.text = tap.name
            binding.chipTapStatus.showTapState(tap.state)
            binding.tvTapLastSeen.text =
                context.getString(R.string.tap_last_seen, lastSeen(tap.lastSeenAt, Date()).toText(context))
            binding.tvTapBattery.text = context.getString(R.string.tap_battery_value, formatVolts(tap.bat, locale))
            binding.tvTapSignal.text = context.getString(R.string.tap_signal_value, formatDbm(tap.rssi, locale))
            binding.tvTapLitresToday.text =
                context.getString(R.string.tap_litres_today_value, formatLitres(tap.litresToday, locale))
            binding.root.setOnClickListener { onClick(tap) }
        }
    }
}
