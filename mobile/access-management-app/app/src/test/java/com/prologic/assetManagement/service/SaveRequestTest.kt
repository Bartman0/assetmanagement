package com.prologic.assetManagement.service

import com.google.gson.Gson
import com.prologic.assetManagement.service.data.CreateWaterSupplyParam
import com.prologic.assetManagement.service.data.WaterParam
import com.prologic.assetManagement.service.data.WaterTestResult
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The supply and water test saves send only what the server stores: no supply belts and no
 * estimated households or beneficiaries, which the server stopped storing in 2023.
 */
class SaveRequestTest {

    private val gson = Gson()

    private fun keys(body: Any): Set<String> = gson.toJsonTree(body).asJsonObject.keySet()

    @Test
    fun waterSupplyRecord() {
        val oneDay = CreateWaterSupplyParam(dateFrom = "2026-12-01", dateTo = null, totalSupply = "4200", isDaily = true)
        assertEquals(setOf("date_from", "total_supply", "is_daily"), keys(oneDay))
        val range = oneDay.copy(dateTo = "2026-12-03")
        assertEquals(setOf("date_from", "date_to", "total_supply", "is_daily"), keys(range))
    }

    @Test
    fun waterTestResult() {
        val result = WaterTestResult("2026-12-01", null, listOf(WaterParam("1", "7.1")))
        assertEquals(setOf("date_from", "test_result_parameter"), keys(result))
    }
}
