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

import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
    alias(libs.plugins.room)
    alias(libs.plugins.navigation.safeargs)
    alias(libs.plugins.google.services)
    alias(libs.plugins.firebase.crashlytics)
}

android {
    namespace = "com.prologic.assetManagement"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.prologic.assetManagement"
        minSdk = 23
        targetSdk = 31
        versionCode = 14
        versionName = "1.14"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    // The server the app talks to. Release builds always use production. Debug builds use the
    // local test server by default (see docs/plan-android-upgrade.md, "Manual checklist"), so a
    // test run never writes to production; -PamsApiBaseUrl=<url> points a debug build elsewhere.
    val productionApi = "http://3.110.105.23/api/v1/"
    val localApi = "http://10.0.2.2:8001/api/v1/"  // the host's port 8001, seen from the emulator

    buildTypes {
        getByName("debug") {
            isDebuggable = true
            val api = (project.findProperty("amsApiBaseUrl") as String?) ?: localApi
            buildConfigField("String", "API_BASE_URL", "\"$api\"")
        }
        getByName("release") {
            buildConfigField("String", "API_BASE_URL", "\"$productionApi\"")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        viewBinding = true
        buildConfig = true  // off by default since AGP 8; the app reads API_BASE_URL and APPLICATION_ID
    }

    // The app switches between English and Nepali itself (LocaleUtil), so a release bundle must
    // install both languages; by default Google Play only installs the phone's language.
    bundle {
        language {
            enableSplit = false
        }
    }

    // Warnings that existed before the upgrade (step 0 of docs/plan-android-upgrade.md, rebuilt for
    // lint 8.13 in step 2); lint reports only new ones. Rebuild it with ./gradlew updateLintBaseline.
    // Dependency-version warnings are left out on purpose: they are the to-do list for step 4.
    lint {
        baseline = file("lint-baseline.xml")
        // Fatal since AGP 8: targetSdk 31 is below what Google Play accepts. Step 5 raises
        // targetSdk to 36; remove this line then.
        disable += "ExpiredTargetSdkVersion"
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

// Export Room's schema, so the migrations can be checked against it (DatabaseMigrationTest).
room {
    schemaDirectory("$projectDir/schemas")
}

dependencies {
    implementation(fileTree(mapOf("dir" to "libs", "include" to listOf("*.jar"))))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.constraintlayout)
    implementation(libs.androidx.navigation.fragment)
    implementation(libs.androidx.navigation.ui)
    implementation(libs.androidx.activity)
    implementation(libs.androidx.fragment)
    implementation(libs.androidx.recyclerview)
    implementation(libs.androidx.swiperefreshlayout)  // CircularProgressDrawable in ImageUtil
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.androidx.lifecycle.livedata)

    implementation(libs.material)
    implementation(libs.timber)
    implementation(libs.retrofit)
    implementation(libs.retrofit.converter.gson)
    implementation(libs.okhttp.logging)
    implementation(libs.glide)

    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)
    implementation(libs.firebase.analytics)
    implementation(libs.firebase.crashlytics)

    implementation(libs.hilt.android)
    implementation(libs.hilt.navigation.fragment)
    ksp(libs.hilt.compiler)

    implementation(libs.room.runtime)
    implementation(libs.room.ktx)
    ksp(libs.room.compiler)

    testImplementation(libs.junit)
    androidTestImplementation(libs.espresso.core)
}
