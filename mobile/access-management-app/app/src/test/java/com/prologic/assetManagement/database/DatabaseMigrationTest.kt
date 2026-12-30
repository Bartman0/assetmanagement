package com.prologic.assetManagement.database

import com.google.gson.JsonObject
import com.google.gson.JsonParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Room checks on open that a migrated table matches the entity exactly. Instrumented tests
 * can't run here, so this compares the migration's SQL with the schema Room exports for the
 * entity (app/schemas, written by the build through room.schemaLocation).
 */
class DatabaseMigrationTest {

    private fun schema(version: Int): JsonObject {
        val file = File("schemas/com.prologic.assetManagement.database.AppDatabase/$version.json")
        assertTrue("${file.absolutePath} is missing; build the app first", file.exists())
        @Suppress("DEPRECATION")
        return JsonParser().parse(file.readText()).asJsonObject.getAsJsonObject("database")
    }

    private fun entity(schema: JsonObject, table: String): JsonObject =
        schema.getAsJsonArray("entities").map { it.asJsonObject }.single { it.get("tableName").asString == table }

    @Test
    fun migrationGoesFrom3To4() {
        assertEquals(3, MIGRATION_3_4.startVersion)
        assertEquals(4, MIGRATION_3_4.endVersion)
        assertEquals(4, schema(4).get("version").asInt)
    }

    @Test
    fun migrationCreatesTheTapStatusTableAsRoomDoes() {
        val createSql = entity(schema(4), "TapStatus").get("createSql").asString
            .replace("\${TABLE_NAME}", "TapStatus")
        assertEquals(createSql, CREATE_TAP_STATUS_TABLE)
    }

    @Test
    fun version4KeepsTheCashbookTable() {
        // The migration only adds a table; the cashbook table is the one version 3 had.
        val tables = schema(4).getAsJsonArray("entities").map { it.asJsonObject.get("tableName").asString }.toSet()
        assertEquals(setOf("Cashbook", "TapStatus"), tables)
    }
}
