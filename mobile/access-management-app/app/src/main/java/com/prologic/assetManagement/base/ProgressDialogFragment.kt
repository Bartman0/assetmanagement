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

package com.prologic.assetManagement.base

import android.app.Dialog
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.Window.FEATURE_NO_TITLE
import androidx.fragment.app.DialogFragment
import androidx.navigation.fragment.findNavController
import androidx.navigation.fragment.navArgs
import com.google.android.material.bottomsheet.BottomSheetDialogFragment
import com.prologic.assetManagement.R
import com.prologic.assetManagement.databinding.FragmentProgressDialogBinding


/**
 * [ProgressDialogFragment] is a loading progress dialog
 */
class ProgressDialogFragment : DialogFragment() {

    private val args: ProgressDialogFragmentArgs by navArgs()

    private var _binding: FragmentProgressDialogBinding? = null
    private val binding get() = _binding!!
    override fun onCreateView(
        inflater: LayoutInflater, container: ViewGroup?,
        savedInstanceState: Bundle?
    ): View? {
        // Inflate the layout for this fragment
        _binding = FragmentProgressDialogBinding.inflate( inflater,container, false)
        return binding.root
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        binding.tvLoadTitle.text = args.loadTitle

    }


    override fun getTheme(): Int {
        return R.style.full_screen_dialog
    }
    override fun onStart() {
        super.onStart()
        val dialog = dialog
        if (dialog != null) {

            dialog.window?.setDimAmount(0f)
            // dialog.window?.setBackgroundDrawableResource(android.R.color.transparent);
            dialog.window?.setLayout(
                ViewGroup.LayoutParams.MATCH_PARENT ,
                ViewGroup.LayoutParams.MATCH_PARENT
            )


        }
        // A response can arrive before this dialog is on screen: offline, a save fails at once.
        // hideProgressDialog() then pops this dialog's back stack entry while the fragment isn't
        // added yet, so Navigation has nothing to dismiss and the dialog would stay open for good.
        // If the entry is gone by the time the dialog starts, close it.
        //
        // Remove the fragment instead of calling dismiss(): dismiss() hides the dialog first, and
        // then Navigation's observer (2.4.0-alpha09) looks up the popped entry at ON_STOP and
        // throws NoSuchElementException. With a plain remove the dialog is still showing at
        // ON_STOP, so the observer leaves it alone; onStop and onDestroyView close the dialog.
        if (findNavController().currentDestination?.id != R.id.dialogFragmentProgress) {
            parentFragmentManager.beginTransaction().remove(this).commitAllowingStateLoss()
        }
    }
}