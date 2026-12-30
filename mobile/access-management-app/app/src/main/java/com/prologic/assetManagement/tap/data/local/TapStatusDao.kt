package com.prologic.assetManagement.tap.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import com.prologic.assetManagement.tap.data.TapStatus
import kotlinx.coroutines.flow.Flow

@Dao
abstract class TapStatusDao {

    @Query("SELECT * FROM TapStatus ORDER BY name COLLATE NOCASE")
    abstract fun getTaps(): Flow<List<TapStatus>>

    @Query("SELECT * FROM TapStatus WHERE deviceId = :deviceId")
    abstract fun getTap(deviceId: String): Flow<TapStatus?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    abstract suspend fun insertTaps(taps: List<TapStatus>)

    @Query("DELETE FROM TapStatus")
    abstract suspend fun clearCache()

    /** Replaces the cached list with the one just fetched, so removed taps disappear too. */
    @Transaction
    open suspend fun replaceTaps(taps: List<TapStatus>) {
        clearCache()
        insertTaps(taps)
    }
}
