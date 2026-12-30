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

package com.prologic.assetManagement.network

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext
import com.google.gson.JsonElement
import com.google.gson.JsonParseException
import com.google.gson.JsonParser
import retrofit2.HttpException
import timber.log.Timber
import java.io.IOException

suspend fun <T> safeApiCall(
    dispatcher: CoroutineDispatcher,
    apiCall: suspend () -> T
): ResponseWrapper<T> {
    return withContext(dispatcher) {
        try {
            Timber.d("inside try")
            ResponseWrapper.Success(apiCall.invoke())

        } catch (throwable: Throwable) {
            Timber.d("inside catching::" + throwable.message)

            throwable.printStackTrace()
            when (throwable) {

                is NoConnectionException -> {
                    ResponseWrapper.NoConnectionError
                }

                is IOException -> {
                    ResponseWrapper.NetworkError
                }
                is HttpException -> {
                    val code = throwable.code()
                    Timber.d("the code is:"+code)
                    if (code == 500) {
                        Timber.d("the code is:"+code)
                        ResponseWrapper.GenericError(ApiError("Server error", 500))
                    }else {
                        val errorResponse = convertErrorBody(throwable)
                        ResponseWrapper.GenericError(errorResponse)
                    }

                }

                else -> {
                    ResponseWrapper.GenericError(null)
                }
            }
        }
    }
}

private fun convertErrorBody(throwable: HttpException): ApiError? {
    val body = try {
        throwable.response()?.errorBody()?.string()
    } catch (exception: Exception) {
        null
    } ?: return null
    return ApiError(apiErrorMessage(body) ?: "Something wrong happened", throwable.code())
}

/**
 * The message in an error body from the server, or null if there is none. Looks at "detail",
 * "error" (the server's key for non-field errors), "message" and "maintenance_date" first, then
 * at any other field ("date_from: ..."). DRF sends most messages as a list of strings, e.g.
 * {"error": ["The supply on 2026-12-30 is measured by TokenTap and can't be changed by hand."]};
 * the strings are joined, without brackets or quotes.
 */
fun apiErrorMessage(body: String?): String? {
    if (body.isNullOrBlank()) return null
    val json = try {
        @Suppress("DEPRECATION") // JsonParser.parseString needs Gson 2.8.6
        JsonParser().parse(body)
    } catch (exception: JsonParseException) {
        return null
    }
    if (json.isJsonArray) return messageOf(json)
    if (!json.isJsonObject) return null // e.g. an HTML error page
    val fields = json.asJsonObject
    for (key in listOf("detail", "error", "message")) {
        fields.get(key)?.let { messageOf(it) }?.let { return it }
    }
    fields.get("maintenance_date")?.let { messageOf(it) }?.let { return "maintenance_date $it" }
    for ((key, value) in fields.entrySet()) {
        messageOf(value)?.let { return "$key: $it" }
    }
    return null
}

private fun messageOf(element: JsonElement): String? = when {
    element.isJsonPrimitive -> element.asString.takeIf { it.isNotBlank() }
    element.isJsonArray -> element.asJsonArray.mapNotNull { messageOf(it) }.joinToString(" ").takeIf { it.isNotBlank() }
    else -> null
}

data class ApiError(var message: String, var responseCode: Int)