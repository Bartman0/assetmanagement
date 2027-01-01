/*
 * <Asset Management Water System for managing water system assets like
 * finance, maintenance and supply by Community Level.>
 *     Copyright (C) <2021>  <Smart Tech Solution PVT. LTD.>
 *     This program is free software: you can redistribute it and/or
 * modify it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *     This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Affero General Public License for more details.
 *     You should have received a copy of the GNU Affero General Public
 * License along with this program.  If not, see
 * <https://www.gnu.org/licenses/>.
 * Smart Tech Solution Pvt. Ltd.
 * Bhakti Thapa Sadak, New Baneshwor,
 * Kathmandu, Nepal
 * Tel: +977-01-5245027
 * Email: info@smarttech.com.np
 * Website: http://www.smarttech.com.np/
 */

package com.prologic.assetManagement.service.ui.supplyService

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.fragment.app.viewModels
import androidx.lifecycle.Observer
import com.prologic.assetManagement.AssetManagementApp
import com.prologic.assetManagement.R
import com.prologic.assetManagement.auth.data.LANGUAGE
import com.prologic.assetManagement.databinding.FragmentSupplyServiceBinding
import com.prologic.assetManagement.network.ResponseWrapper
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.prologic.assetManagement.service.data.WaterSupplyRecordResponse
import com.prologic.assetManagement.util.*
import dagger.hilt.android.AndroidEntryPoint
import java.util.*


@AndroidEntryPoint
class SupplyServiceFragment : Fragment() {

    private val serviceViewModel: SupplyServiceViewModel by viewModels()
    private var _binding: FragmentSupplyServiceBinding? = null

    // This property is only valid between onCreateView and
    // onDestroyView.
    private val binding get() = _binding!!

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?
    ): View? {
        _binding = FragmentSupplyServiceBinding.inflate(inflater, container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)

        binding.btnShowFromDate.setOnClickListener {

            showDatePicker {
                binding.btnShowFromDate.text = it
                serviceViewModel.fromDate = it

                showProgressDialog(getString(R.string.loader_loading))
                serviceViewModel.getWaterSupplyForSelectedDate()
            }

        }
        binding.btnShowToDate.setOnClickListener {

            if (serviceViewModel.fromDate != null) {
                showDatePicker {
                    binding.btnShowToDate.text = it
                    serviceViewModel.toDate = it
                    showProgressDialog(getString(R.string.loader_loading))
                    serviceViewModel.getWaterSupplyForSelectedDate()
                }
            } else {
                showToast(getString(R.string.error_supply_from_date_empty))
            }
        }

        binding.cbToggleDates.setOnCheckedChangeListener { compoundButton, b ->
            if (b) {
                binding.btnShowToDate.show()
            } else {
                serviceViewModel.toDate = null
                binding.btnShowToDate.setText("")
                binding.btnShowToDate.hide()
            }
        }

        serviceViewModel.lookupResponse.observe(viewLifecycleOwner, Observer {
            if (it != null) {
                serviceViewModel._lookupResponse.value = null
                hideProgressDialog()
                resetForm()
                when (it) {
                    is ResponseWrapper.Success -> fillForm(it.value)
                    is ResponseWrapper.GenericError -> {
                        // 404: nothing stored for that date yet, so the form stays empty.
                        if (it.error?.responseCode != 404) showToast(it.error?.message)
                    }
                    is ResponseWrapper.NetworkError -> showToast(getString(R.string.error_something_went_wrong))
                    is ResponseWrapper.NoConnectionError -> requireContext().showNoConnectionErrorDialog()
                }
            }
        })

        serviceViewModel.measuredByTokenTap.observe(viewLifecycleOwner, Observer {
            setMeasuredByTokenTap(it == true)
        })

        serviceViewModel.actionResponse.observe(viewLifecycleOwner, Observer {
            if (it != null) {
                serviceViewModel._actionResponse.value = null
                hideProgressDialog()
                when (it) {
                    is ResponseWrapper.Success -> {
                        resetForm()
                        showToast(getString(R.string.response_save_data_success))
                        serviceViewModel.fromDate = null
                        serviceViewModel.toDate = null
                        serviceViewModel.clearMeasured()

                        binding.btnShowToDate.setText("")
                        binding.btnShowFromDate.setText("")
                    }
                    // Shown in a dialog, so a long message (such as the server refusing to change
                    // a day measured by TokenTap) can be read in full.
                    is ResponseWrapper.GenericError -> showSaveError(it.error?.message)
                    is ResponseWrapper.NetworkError -> showSaveError(null)
                    is ResponseWrapper.NoConnectionError -> requireContext().showNoConnectionErrorDialog()
                }
            }
        })

        binding.btnSaveRecord.setOnClickListener {
            serviceViewModel.totalSupply = binding.etTotalSupply.text.toString()


            val response = serviceViewModel.validateAddIncomeCashbook()
            if (response.valid) {
                serviceViewModel.createWaterSupply()
                showProgressDialog(getString(R.string.loader_saving))
            } else showToast(response.message)


        }
    }

    /** Fills the form with the record stored for the picked date(s). */
    private fun fillForm(record: WaterSupplyRecordResponse) {
        binding.etTotalSupply.setText(record.totalSupply ?: "")
        serviceViewModel.totalSupply = record.totalSupply
    }

    /** A day measured by TokenTap is shown, not edited: the server refuses manual changes. */
    private fun setMeasuredByTokenTap(measured: Boolean) {
        val editable = !measured
        binding.etTotalSupply.isEnabled = editable
        binding.btnSaveRecord.isEnabled = editable
        if (measured) binding.tvMeasuredByTokenTap.show() else binding.tvMeasuredByTokenTap.hide()
    }

    private fun showSaveError(message: String?) {
        MaterialAlertDialogBuilder(requireContext(), R.style.MaterialAlertDialog)
            .setTitle(getString(R.string.supply_save_error_title))
            .setMessage(message ?: getString(R.string.error_something_went_wrong))
            .setNeutralButton(getString(R.string.action_close)) { dialog, _ -> dialog.dismiss() }
            .show()
    }

    private fun resetForm() {
        binding.etTotalSupply.setText("")
        serviceViewModel.totalSupply = null
    }


    override fun onDestroyView() {
        super.onDestroyView()
        _binding = null
    }
}