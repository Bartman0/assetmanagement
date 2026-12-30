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

package com.prologic.assetManagement.database

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.TypeConverters
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import com.prologic.assetManagement.cashbook.data.Cashbook
import com.prologic.assetManagement.cashbook.data.local.CashbookDao
import com.prologic.assetManagement.tap.data.TapStatus
import com.prologic.assetManagement.tap.data.local.TapStatusDao

/**
 * The SQL that creates the TapStatus table, exactly as Room creates it for the entity (Room
 * checks this on open). DatabaseMigrationTest compares it with the exported schema in
 * app/schemas/.
 */
const val CREATE_TAP_STATUS_TABLE =
    "CREATE TABLE IF NOT EXISTS `TapStatus` (`deviceId` TEXT NOT NULL, `name` TEXT NOT NULL, " +
        "`label` TEXT NOT NULL, `status` TEXT NOT NULL, `openAlerts` TEXT NOT NULL, " +
        "`lastSeenAt` INTEGER, `bat` REAL, `solar` REAL, `rssi` REAL, `lat` REAL, `lon` REAL, " +
        "`dispensesToday` INTEGER, `litresToday` REAL, `fetchedAt` INTEGER NOT NULL, " +
        "PRIMARY KEY(`deviceId`))"

/** Version 4 adds the TapStatus cache (TokenTap taps, phase 6) and keeps the cashbook cache. */
val MIGRATION_3_4 = object : Migration(3, 4) {
    override fun migrate(database: SupportSQLiteDatabase) {
        database.execSQL(CREATE_TAP_STATUS_TABLE)
    }
}

@Database(entities = [Cashbook::class, TapStatus::class], version = 4)
@TypeConverters(Converter::class)
abstract class AppDatabase:RoomDatabase() {
    abstract val cashbookDao: CashbookDao
    abstract val tapStatusDao: TapStatusDao

    companion object {
        private const val DB_NAME = "asset_management_database"

        @Volatile
        private var INSTANCE: AppDatabase? = null

        fun getInstance(context: Context): AppDatabase {
            val tempInstance = INSTANCE
            if (tempInstance != null) {
                return tempInstance
            }

            synchronized(this) {
                val instance = Room.databaseBuilder(
                    context.applicationContext,
                    AppDatabase::class.java,
                    DB_NAME
                )
                    // A real migration from 3, so the cached cashbook survives; older versions
                    // (and anything unexpected) still fall back to a fresh database.
                    .addMigrations(MIGRATION_3_4)
                    .fallbackToDestructiveMigration().build()

                INSTANCE = instance
                return instance
            }
        }
    }

}