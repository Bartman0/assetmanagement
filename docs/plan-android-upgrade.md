# Plan: upgrade the Android app to a current toolchain and Android version

**Status: steps 0 to 2 done. Step 0 (branch `feature/android-upgrade-step0`, 2027-01-02): lint baseline, a test server for debug builds, the checklist, and a first checklist run on an Android 16 emulator, with reference screenshots; the run confirmed the `PendingIntent` crash and found seven more bugs that predate the upgrade. Step 1 (branch `feature/android-upgrade-step1`, 2027-01-02): both bugs from the summary and the bugs from the step 0 run fixed, and the build cleaned up, still on the 2021 toolchain; checked on the emulator. Step 2 (branch `feature/android-upgrade-step2`, 2027-01-02): AGP 8.13, Gradle 8.14, Kotlin 2.3 with KSP, JDK 21, a version catalog instead of `buildSrc`, Hilt 2.58, Room 2.8 and minSdk 23; the full checklist passes on the emulator, including an update from the step 1 build. See *Results* under *Manual checklist*. Decisions 1 to 6 made on 2027-01-02; decision 7 (Play Console access and the upload key) is still open.** Written on 2027-01-02. Goal: the Android app (`mobile/access-management-app`) builds with a current JDK, Gradle, Android Gradle plugin (AGP) and Kotlin, uses maintained library versions, and targets Android 16 (API 36), so that Google Play accepts updates again. Caretakers should see the same app afterwards, apart from what Android 13 to 16 require: a notification permission prompt and content drawn behind the system bars.

## Summary

- The app's build is from 2021: Gradle 7.0.2, AGP 7.0.2, Kotlin 1.5.30, JDK 11 in the build image, Java 8 bytecode. Many libraries are alpha versions from 2021. It targets Android 12 (API 31).
- **Google Play doesn't accept this app as an update.** Since 2026-08-31, updates of phone apps must target API 36. An app that targets less than API 35 is also hidden from new users on newer Android versions. Any release of the Android fixes made in December 2026 and January 2027 needs this upgrade first.
- **Two bugs affect today's app** and have to be fixed in any case:
  - A push notification that arrives while the app is open probably crashes it on Android 12 and newer: the `PendingIntent` in `firebase/MessagingService.kt` has no `FLAG_IMMUTABLE`, which apps targeting API 31 must set.
  - Taking a photo asks for storage permissions that the camera flow doesn't need. Once the app targets API 33, Android 13 and newer never grant them, so photos for cashbook, maintenance and closing would stop working.
- The target is JDK 25, Gradle 9, AGP 9, Kotlin 2 with KSP instead of kapt, current AndroidX, Firebase, Hilt, Room, Retrofit and OkHttp versions, compileSdk and targetSdk 36, and minSdk 23.
- The work is split into seven steps, 0 to 6. Each is a separate branch; the app builds and its tests pass after each one. Only the last step is released to Google Play, because the Play Store only accepts the final target.
- **Not in scope:** moving to Jetpack Compose or Material 3, replacing LiveData with Flow, HTTPS for the API (see *Known issues* in [architecture.md](architecture.md)), and moving the base URL out of the code.

## What exists now

Counted in `mobile/access-management-app` on 2027-01-02:

- **Code size:** 118 Kotlin files in one module, `app`. `settings.gradle.kts` also includes `:repository` and `:core`, which don't exist.
- **Build scripts:**
  - Kotlin DSL, with versions in `buildSrc` (`Versions.kt`, `Dependencies.kt`).
  - Plugins come in through the old `buildscript { classpath(…) }` block.
  - `kotlin("android")` and `id("kotlin-android")` are both applied.
  - `compileSdkVersion(31)`, no `namespace`, `android.enableJetifier=true`.
  - `dataBinding` is on, but no layout uses it. `BuildConfig.APPLICATION_ID` is used in 3 places; from AGP 8, `BuildConfig` is off unless switched on.
- **Annotation processing:** kapt for Hilt, Room and Glide. No `@GlideModule` exists, so the Glide compiler does nothing.
- **Versions:**

  | Component | Now |
  |---|---|
  | Gradle wrapper | 7.0.2 |
  | Android Gradle plugin | 7.0.2 |
  | Kotlin | 1.5.30 |
  | JDK (build image `cimg/android:2021.10`) | 11 |
  | Java/Kotlin bytecode target | 1.8 |
  | compileSdk / targetSdk / minSdk | 31 / 31 / 21 |
  | Hilt | 2.38.1 |
  | Room | 2.4.0-alpha04 |
  | Navigation (with Safe Args) | 2.4.0-alpha09 |
  | Lifecycle / Fragment / Activity | 2.4.0-alpha03 / 1.4.0-alpha09 / 1.4.0-alpha02 |
  | AppCompat / ConstraintLayout / Material | 1.3.0-alpha02 / 2.1.0-alpha2 / 1.5.0-alpha01 |
  | DataStore | 1.0.0 |
  | Firebase BoM / google-services / Crashlytics plugin | 28.4.2 / 4.3.10 / 2.8.0 |
  | Retrofit / OkHttp logging | 2.9.0 / 4.8.1 |
  | Glide / Timber / CircleImageView | 4.12.0 / 5.0.1 / 3.1.0 |
  | JUnit / Espresso | 4.13 / 3.3.0 |

- **Platform APIs that newer Android versions changed:**
  - No `POST_NOTIFICATIONS` permission (needed from Android 13 for the tap alerts and other pushes).
  - `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE`, checked before taking a photo (`base/BaseDialogMultimediaFragment.kt`). The photo itself goes through `ActivityResultContracts.TakePicture` and a `FileProvider`, which need no storage permission.
  - `android:statusBarColor` in three themes. Android 15 draws apps edge to edge for apps targeting API 35 and ignores this colour; Android 16 removes the opt-out for apps targeting API 36.
  - The language switch (`util/LocaleUtil.kt`) uses `Resources.updateConfiguration` and `Locale.setDefault`, which are deprecated.
  - `overridePendingTransition` in `MainActivity` (deprecated in Android 14).
  - No native libraries of its own; to be confirmed for the dependencies (Google Play's 16 KB page size rule).
- **Other things found on the way:**
  - OkHttp logs full request and response bodies in every build (`HttpLoggingInterceptor.Level.BODY`), including passwords and tokens.
  - `CircleImageView` and `androidx.legacy:legacy-support-v4` are dependencies but unused.
  - A `TODO("VERSION.SDK_INT < JELLY_BEAN_MR2")` branch in `BaseDialogMultimediaFragment` that would crash if it ran; minSdk 21 already rules it out.
- **Tests:** 51 unit tests, among them the Room migration test, which reads the exported schemas in `app/schemas`. One instrumented test (the template `ExampleInstrumentedTest`). No UI tests.

## Target versions

Google Play's rules and the build tool requirements were checked on 2027-01-02 (see *Sources*). For the libraries, each step takes the newest stable version at the time it starts; the table gives the minimum that fits.

| Component | Target | Why |
|---|---|---|
| targetSdk / compileSdk | 36 / 36 | Google Play requires targetSdk 36 for updates. compileSdk 37 is possible with AGP 9.5, but isn't needed. |
| minSdk | 23 (decision 1, decided) | Firebase BoM 34 and current AndroidX libraries need 23. |
| JDK (runs the build) | 25, from step 3 (decision 2, decided) | The current LTS. Gradle runs on it from 9.1, Kotlin from 2.3, and Android Studio 2026.2 ships a JetBrains Runtime 25. AGP 8 is a poor fit (see decision 2). |
| Bytecode target | 17 | The usual target with AGP 8 and 9; independent of the JDK that runs the build. |
| Gradle | 9.x, as the AGP release requires | AGP 9.4 needs Gradle 9.6 or later. |
| AGP | 9.x | AGP 9 has Kotlin built in; AGP 9.5 supports up to API 37. |
| Kotlin | 2.x, the version AGP's built-in Kotlin uses or newer | The K2 compiler. |
| Annotation processing | KSP (2.3.6 or later) | kapt is in maintenance mode; Hilt and Room support KSP. |
| Hilt | 2.59.2 or later | The minimum for AGP 9, according to Google's AGP 9 migration guidance. |
| Room | 2.7 or later, with the Room Gradle plugin | KSP and Kotlin 2 support; the plugin exports the schemas. |
| AndroidX (Core, AppCompat, Fragment, Activity, Lifecycle, Navigation, ConstraintLayout, RecyclerView, ViewPager2, DataStore) | newest stable | Off the 2021 alphas. |
| Material Components | newest 1.x | The app keeps its `Theme.MaterialComponents` look (decision 5, decided). |
| Firebase | BoM 34 or later, google-services 4.4, Crashlytics plugin 3 | BoM 34 dropped the KTX modules, which the app doesn't use. |
| Retrofit / OkHttp | 3.x / 5.x | The maintained lines. |
| Glide / Timber | newest stable, without the Glide compiler | |
| Build image | `cimg/android:2026.12.1` or newer | Has JDK 17, 21 and 25 (25.0.5.1 at `/usr/lib/jvm/java-25-openjdk-amd64`; the default `java` is 21) and SDK platforms 34 to 37.2. Checked on 2027-01-02. |

## Decisions

Decisions 1 to 6 were made on 2027-01-02: minSdk 23 and the version catalog explicitly, the others as recommended. Decision 7 is still open.

1. **minSdk.** Raise it from 21 (Android 5) to 23 (Android 6) (recommended). Firebase BoM 34 and current AndroidX require it, and Android 5 phones are eleven years old. The alternative is to stay on Firebase BoM 33 and older AndroidX, which ages fast. Check with the people who know the caretakers' phones whether any still run Android 5. **Decided: minSdk 23.**
2. **JDK.** JDK 21, or JDK 25, the newest LTS, if every tool in the chain supports it. **Decided: JDK 25**, after checking the chain on 2027-01-02:
   - Gradle runs on JDK 25 from 9.1; AGP 9 needs Gradle 9.6 or later anyway.
   - Kotlin supports JDK 25 from 2.3.
   - Android Studio 2026.2 ships a JetBrains Runtime 25.
   - `cimg/android:2026.12.1` includes JDK 25.
   - AGP 9.5 builds are reported to work on JDK 25 (AGP 9.5.3 with Gradle 9.9.4), but Google's release notes only name JDK 17 as the minimum, without an upper limit. KSP and Hilt run inside the Kotlin compiler; no problems with JDK 25 are reported, but none are ruled out either.
   - Gradle 8 doesn't run on JDK 25, and AGP 8 is reported to break on Gradle 9.6 and later. AGP 8 on JDK 25 would need Gradle 9.1 to 9.5, a combination Google doesn't list, for a step that only lasts until step 3. So step 2 (AGP 8) builds on JDK 21, and step 3 moves to JDK 25 together with AGP 9. If JDK 25 causes a problem there, going back to 21 is a one-line change.
3. **Build scripts.** Replace `buildSrc` with a Gradle version catalog (`gradle/libs.versions.toml`) and the `plugins { }` block (recommended). That's the format the AGP upgrade assistant, Android Studio and Dependabot understand, and a version bump stops recompiling `buildSrc`. The alternative is to keep `buildSrc` and only change versions. **Decided: version catalog and `plugins { }` block.**
4. **Code shrinking (R8) for release builds.** Keep it off for this upgrade (recommended). The app uses Gson, which reads fields by reflection, so turning R8 on needs keep rules for every request and response class and a full test round. It can be a later step. **Decided: R8 stays off.**
5. **Look.** Keep `Theme.MaterialComponents` (recommended). Material 3 changes colours, shapes and type across the app and is a redesign, not an upgrade. **Decided: keep `Theme.MaterialComponents`.**
6. **Language switch.** Move `LocaleUtil` to AppCompat's per-app languages (`AppCompatDelegate.setApplicationLocales`, with a `locales_config.xml`) (recommended). It replaces the deprecated calls, keeps working on old Android versions, and on Android 13 and newer it also shows the app's language in the system settings. The alternative is to keep the deprecated calls, which still work for now. **Decided: per-app languages, in step 5.**
7. **Who tests on which phones, and who releases.** Someone needs at least:
   - one phone or emulator with Android 6, one with Android 12 and one with Android 16, used in English and Nepali;
   - access to the Google Play Console entry for `com.prologic.assetManagement` and the upload key. Neither is in this repo. If the upload key is lost, Play Console support can reset it, which takes a few days. Check this before step 1, not at the end. **Still open.**

## Steps

### Step 0: safety net (no upgrades)

- **Build and unit tests:** the Docker command in the app's README (`assembleDebug testDebugUnitTest`) is the baseline; it passes with 51 tests.
- **Lint baseline:** run `lintDebug` and keep the result, so later steps can tell new warnings from old ones.
- **A test server for the app:** debug builds must not write to production, so they need a server address of their own.
- **Manual checklist** (see *Manual checklist* below), run on the current app in English and Nepali and repeated after every step.
- **Screenshots** of the main screens on one phone size, as the reference for the edge-to-edge change in step 5.
- **Check the two bugs** from the summary on an Android 12+ phone or emulator: a push with the app open, and taking a photo.

**Built** (branch `feature/android-upgrade-step0`, 2027-01-02):

- **Lint baseline:** `app/lint-baseline.xml`, set in `app/build.gradle.kts` (`lintOptions { baseline(…) }`). The current app has 266 lint warnings and no errors. The most frequent:
  - `SetTextI18n` (38), `UnusedResources` (37), `RtlHardcoded` (36), `Typos` (35) and `HardcodedText` (30);
  - the two bugs from the summary: `UnspecifiedImmutableFlag` and `ScopedStorage` (one each).

  With the baseline, `lintDebug` passes and reports only new warnings. A test layout with a hard-coded text gave exactly 2 new warnings. Lint 7.0.2 says "44 warnings filtered by baseline" and "222 … listed in the baseline file but not found", but that count is wrong: without the baseline, or with an empty one, the same run reports all 266. Step 2 moves the setting to AGP 8's `lint { baseline = … }`, and newer lint versions bring new checks, so the baseline gets regenerated there and the new warnings compared.
- **Server address:**
  - The Retrofit base URL now comes from `BuildConfig.API_BASE_URL`. Release builds use production, `http://3.110.105.23/api/v1/`, as before.
  - Debug builds use `http://10.0.2.2:8001/api/v1/`, the local test server as the emulator sees it. `-PamsApiBaseUrl=<url>` overrides that.
  - A debug-only `network_security_config.xml` (`app/src/debug/res/xml`) also allows plain HTTP to `10.0.2.2` and `localhost`.
- **Test server:** `mobile/access-management-app/local-server/compose.yml` publishes the API of the browser test stack (with its demo data) on the host's port 8001. Checked: both demo caretakers log in, and requests with the emulator's host name `10.0.2.2` are accepted.
- **Checks:**
  - The debug and release builds and the 51 unit tests pass.
  - The generated `BuildConfig` has the local address in debug and production in release.
- **Device run** on an Android 16 emulator, in English and Nepali: 11 of the 15 items pass, 4 of them with a remark; 3 and 13 fail; 15 crashes as expected; 14 is not conclusive. Items 14 and 15 used a local test message instead of Firebase. Both bugs from the summary show up:
  - **Push with the app open:** the app crashes (`IllegalArgumentException … FLAG_IMMUTABLE or FLAG_MUTABLE`, `MessagingService.kt:58`).
  - **Taking a photo:** it works, but first the app asks for access to all photos, videos, music and audio (the storage permission).

  Details and the other bugs: *Results* under *Manual checklist*. Screenshots: [android-screenshots/step0](android-screenshots/step0).

### Step 1: fixes and cleanup on the current toolchain

No version changes, so any problem here is the fix, not an upgrade.

- `MessagingService`: create the `PendingIntent` with `FLAG_IMMUTABLE`.
- Taking and picking photos: remove the storage permission check and the two storage permissions from the manifest. `TakePicture` with the `FileProvider` and `GetContent` need none. Remove the dead `JELLY_BEAN_MR2` branch.
- Log HTTP bodies only in debug builds (`Level.NONE` in release).
- `settings.gradle.kts`: include only `:app`.
- Remove unused dependencies: CircleImageView, `legacy-support-v4`, the Glide compiler, and `swipeRefresh` from `Versions.kt`.
- Switch off `dataBinding`. Remove the duplicate `kotlin-android` plugin and the unused `kotlin_version` extra.
- Try `android.enableJetifier=false`. Once CircleImageView and `legacy-support-v4` are gone, nothing should need it.

**Found in the step 0 run** (see *Results* under *Manual checklist*); these are small, and fixing them here keeps them apart from the upgrade:

- Cashbook: show an empty month as empty (`setUpListView` skips empty lists), so deleted and old entries disappear.
- Cashbook: a failed save, for example offline, must close the *Loading…* dialog and show the error.
- Language: after a restart in Nepali, request Nepali from the server.
- Maintenance logs: send `interval_unit` `Day` with the interval, or let the server default to days for logs from the app. This changes stored data, so check how the web app shows these logs first.
- Smaller: the title of the cashbook edit dialog, the log count in the maintenance list, and the "March 2021" placeholder on the notifications screen.

**Done when:** the build and unit tests pass, and the checklist passes on Android 12+, including a push with the app open and a camera photo.

**Built** (branch `feature/android-upgrade-step1`, 2027-01-02):

- **Push with the app open:** `MessagingService` creates its `PendingIntent` with `FLAG_IMMUTABLE` (from API 23; minSdk is still 21).
- **Photos:** the storage permission check, its dialog and strings, the two storage permissions and the dead `JELLY_BEAN_MR2` branch are gone. The camera writes through the `FileProvider` into app-specific storage, and picking goes through the system picker; neither needs a permission. The merged manifest has no storage permission left.
- **HTTP logging:** bodies in debug builds only, nothing in release builds.
- **Build scripts:** `settings.gradle.kts` includes only `:app`; CircleImageView, `legacy-support-v4` and the Glide compiler are removed; `dataBinding`, the duplicate `kotlin-android` plugin and the `kotlin_version` extra are gone; `android.enableJetifier=false`. One correction to the list above: `swipeRefresh` *is* used (`CircularProgressDrawable` in `util/ImageUtil.kt`) and came in through `legacy-support-v4`, so it's now a direct dependency, at 1.0.0, the version `legacy-support-v4` brought in.
- **Cashbook list:** `setUpListView` passes empty lists to the adapter, so a deleted entry disappears and a month without entries shows none.
- **Stuck *Loading…* dialog:** the cause was a race, not the cashbook. Offline, a request fails at once, and the response arrived before the progress dialog's fragment transaction had run. `hideProgressDialog()` then popped the back stack entry while the fragment didn't exist yet, so Navigation had nothing to dismiss and the dialog appeared afterwards with nothing left to close it. `ProgressDialogFragment` now removes itself if its entry is gone by the time it starts. It removes itself with a fragment transaction instead of `dismiss()`, because Navigation 2.4.0-alpha09 throws `NoSuchElementException` when a dialog is dismissed after its entry was popped. This fixes every screen that uses the progress dialog, including an offline login.
- **Language:** each login stored the user's language from the server without redrawing the screen. After a restart in Nepali the labels stayed Nepali while `TokenInterceptor` read the new value and asked for English. Now the language chosen on the phone (the flag button) wins. The server's language only counts when the phone has no choice stored yet, at a first login; the app then restarts in it, as the flag button does, without asking for the passcode again.
- **Maintenance logs:** a new log from the app sends `interval_unit` `Day`, which matches the dialog's "Interval (in days)". Edits send no unit, so a log made in the web app with months keeps it. The web app shows the unit next to the number ("7 Day"), so it's what the log list shows now. Logs the app saved before keep their `Year`; the server can't tell them apart from logs made in the web app.
- **Smaller:**
  - the cashbook dialog says "Edit income" or "Edit expenditure" when editing (with Nepali texts);
  - the maintenance list and the component detail reload when a dialog on top closes, so "Log Entries" counts new logs (`onReturnFromDialog` in `util/ViewUtil.kt`);
  - the unused "March 2021" button on the notifications screen is gone.
- **Found, not fixed:** in the week view, `getIncome` creates its filler rows for empty days with type `EXPENDITURE`, so they show in the expense list instead of the income list. Fixing the type would make the income week view show the same "---" rows under an empty date header that the expense view has; that's a design question for whoever uses the week view.
- **Checks:**
  - the debug and release builds and the 51 unit tests pass;
  - lint reports no new warnings;
  - the release `BuildConfig` still has the production address;
  - the checklist run below.

### Step 2: build toolchain, part 1 (AGP 8, Kotlin 2, KSP)

A direct jump from AGP 7.0 to 9 is too large to debug; AGP 8.13 is the last release before the 9 line and supports compileSdk 36.

- JDK 21 for this step (AGP 8 and JDK 25 don't fit well, see decision 2): locally, and `cimg/android:2026.12.1` or newer as the build image, whose default `java` is 21. Update the README's Docker command.
- Gradle wrapper to the newest 8.x that AGP 8.13 supports, with `distributionSha256Sum` set.
- Build scripts (decision 3): a version catalog and the `plugins { }` block instead of `buildSrc` and `buildscript { classpath }`.
- AGP 8.13: `namespace = "com.prologic.assetManagement"`, `compileSdk = 35` as a first step, `buildFeatures { buildConfig = true }`, bytecode target 17. AGP 8 also makes R classes non-transitive, which only matters for library modules.
- Kotlin 2.x (K2 compiler). Fix what the stricter compiler reports.
- kapt → KSP for Hilt and Room, at versions that support both; the Room Gradle plugin for the schema export. The migration test has to keep passing against the existing schemas 1 to 4.

**Done when:** the build and unit tests pass, the lint report has no new errors, and the checklist passes. The Room schema for version 4 is unchanged.

**Built** (branch `feature/android-upgrade-step2`, 2027-01-02):

- **Build image and JDK:** `cimg/android:2026.12.1`, JDK 21.0.13. Its build user has uid 1001 instead of 3434, so it can't write to the old Gradle cache volume; it uses a new volume, `am-gradle-cache-2026`, which has to be given to uid 1001 once (README).
- **Build scripts:** `buildSrc` is gone. Versions are in `gradle/libs.versions.toml`; `settings.gradle.kts` declares the repositories (`pluginManagement`, `dependencyResolutionManagement`), and both build files use the `plugins { }` block with `alias(libs.plugins.…)`. The root `clean` task is gone; `./gradlew clean` now only deletes `app/build`, not the project's `build/` folder.
- **Gradle wrapper:** 8.14.9, with `distributionSha256Sum`; the wrapper jar and scripts were regenerated and the jar matches Gradle's published checksum.
- **AGP 8.13.2:** `namespace` (and no `package` in the manifest), `compileSdk = 35`, `buildConfig = true`, Java and Kotlin bytecode 17, `lint { }` instead of `lintOptions`.
- **Kotlin 2.3.21, not the newest 2.5:** Hilt 2.58 (below) predates Kotlin 2.5. Step 3 can move Kotlin on together with Hilt.
- **KSP 2.3.16** instead of kapt, for Hilt and Room. The Room Gradle plugin exports the schema to `app/schemas` as before.
- **Versions the toolchain forced** (the plan kept the others for step 4):
  - **Hilt 2.58:** the 2.38 Gradle plugin doesn't work on AGP 8, and 2.58 is the last Hilt release that still supports AGP 8; 2.59 and later need AGP 9 (step 3).
  - **Room 2.8.5:** Room 2.4's KSP support is too old for Kotlin 2. Room 2.8 needs minSdk 23, so **minSdk is 23 from this step** (decision 1).
  - **Navigation Safe Args plugin 2.7.7**, the newest before Navigation became Kotlin Multiplatform; the 2.4 plugin doesn't work with AGP 8. The Navigation libraries themselves stay at 2.4.0-alpha09 until step 4; the generated code compiles against them and the checklist passed.
  - **google-services 4.4.4 and the Crashlytics plugin 3.0.8**, because the 2021 plugins don't support AGP 8. The Firebase libraries (BoM 28.4.2) are unchanged.
  - **Hilt 2.58 and Room 2.8 pull in** Core 1.8.0, Activity and Fragment 1.5.1, Lifecycle 2.5.1, SavedState 1.2.0, coroutines 1.8.1 and newer annotation and collection libraries. The old `-ktx` artifacts then clashed with the new base ones (duplicate `ViewModelLazy`), so `core-ktx`, `activity-ktx`, `fragment-ktx` and `lifecycle-livedata-ktx` are declared at those same versions. The catalog says so; step 4 moves them to the newest versions.
- **The stricter compiler** found six errors, none of them a behaviour change: `LocaleListCompat.get()` is nullable since Core 1.8 (`LocaleUtil`); `MultipartBody.Part?.createFormData` made the photo part nullable (`RemoteCashbookSource`, `RemoteMaintenanceSource`); and two `when` blocks in `CashbookViewModel` that only handle success now need an `else` (errors still leave the totals as they were). 41 compiler warnings remain, all in old code (deprecated Android calls that steps 4 and 5 replace, Java nullability, annotation targets).
- **Lint 8.13:**
  - `ExpiredTargetSdkVersion` (targetSdk 31 is below what Play accepts) is fatal in release builds since AGP 8; it's disabled until step 5 raises targetSdk.
  - Two new errors in old code: a misleading indentation in `LoginViewModel` (fixed) and `DiffUtilEquals` in `CashbookTotalAdapter`, a false alarm because Kotlin lists compare by content (suppressed, with a comment).
  - minSdk 23 made two version checks dead code (`MessagingService`, `WifiService`); removed.
  - The baseline was rebuilt for lint 8.13 with `updateLintBaseline`: 283 entries, from the new checks on old code (`UseKtx`, `SetTextI18n` and others). Ten stale entries dropped out. The 28 dependency-version warnings are left out of the baseline on purpose, so lint keeps listing them until step 4.
  - `AppBundleLocaleChanges`: a release *bundle* would by default only install the phone's language, so switching the app to Nepali on an English phone would show English. `bundle { language { enableSplit = false } }` keeps both languages in every install; this matters for step 6.
- **Checks:**
  - assembleDebug, assembleRelease, the 51 unit tests and lint pass; lint reports only the 28 version warnings;
  - the exported schema `4.json` is byte-identical, with the same identity hash;
  - the release build still has the production address, the debug build the test server;
  - the merged manifest has minSdk 23 and no new permissions;
  - the full checklist, and an update from the step 1 build (see below).

### Step 3: build toolchain, part 2 (AGP 9, Gradle 9)

- AGP 9 and the Gradle 9 version it requires.
- JDK 25 (decision 2): in the Docker build set `JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64`; locally, Android Studio's bundled runtime or a JDK 25 as the Gradle JDK. Optionally a Gradle daemon toolchain (`gradle/gradle-daemon-jvm.properties`) so every machine uses 25. The bytecode target stays 17.
- AGP 9 has Kotlin built in: remove the Kotlin Android plugin; set the Kotlin version through the built-in support.
- Follow the AGP upgrade assistant for the DSL changes AGP 9 makes; the app has one module and no custom build logic, so these should be small.
- Hilt and KSP to at least the minimums for AGP 9 (Hilt 2.59.2, KSP 2.3.6). Step 2 had to stop at Hilt 2.58 and therefore Kotlin 2.3; move Kotlin to the version AGP 9 uses or newer here.
- `compileSdk = 36`.

**Done when:** as step 2.

### Step 4: libraries

One commit per group, so a problem can be traced to it:

- **AndroidX:** Core, AppCompat, Fragment, Activity, Lifecycle, Navigation with Safe Args (13 files use it; step 2 moved only the Safe Args plugin, to 2.7.7, so align the libraries and the plugin), ConstraintLayout, RecyclerView, ViewPager2, DataStore, all to the newest stable. Replace `overridePendingTransition` with `overrideActivityTransition` where the API level allows.
- **Material Components:** newest 1.x; check the dialogs and the tab bar against the screenshots.
- **Firebase:** BoM 34 or later. (google-services 4.4, the Crashlytics plugin 3 and minSdk 23 came in step 2.)
- **Networking:** Retrofit 3 and OkHttp 5. Retrofit 3's Gson converter keeps the same JSON handling; the API contract test on the server (`client_flows()`) and `SaveRequestTest` cover the request bodies.
- **Coroutines:** declare `kotlinx-coroutines-android` explicitly; it now only comes in through other libraries.
- **Other:** Glide, Timber, JUnit 4.13.2, AndroidX Test and Espresso.

**Done when:** the build, unit tests and checklist pass, and the dependency report has no alpha or beta versions left.

### Step 5: target Android 16 (targetSdk 36)

Android's behaviour changes for apps that target newer versions, taken one at a time:

- **Android 13 (33):**
  - Ask for `POST_NOTIFICATIONS` after login, with a short explanation first: tap alerts depend on it. If the caretaker refuses, show a hint on the Taps tab.
  - Check that photo picking (`GetContent`) still works; optionally move to the Photo Picker (`PickVisualMedia`).
  - Per-app languages (decision 6).
- **Android 14 (34):** no foreground services, exact alarms or implicit intents to other apps' components are used; check that the `FileProvider` and notification intents still work.
- **Android 15 (35):** edge to edge. Handle window insets in `MainActivity` and the full-screen dialogs so the toolbar, bottom navigation and forms aren't covered by the status and navigation bars. Remove `android:statusBarColor`. Compare with the step 0 screenshots.
- **Android 16 (36):**
  - The edge-to-edge opt-out is gone, so the previous point must be complete.
  - Predictive back is on: check that back in dialogs, the navigation graph and the image picker behaves as before.
  - On tablets and foldables Android ignores orientation and resizability limits; the manifest sets none, so only check that the forms remain usable in landscape.
- **16 KB pages:** check the release APK with the APK Analyzer for native libraries and their alignment.
- Remove `disable += "ExpiredTargetSdkVersion"` from the `lint { }` block (added in step 2).

**Done when:** the checklist passes on Android 6, 12 and 16 in English and Nepali, with the notification permission both granted and refused.

### Step 6: release

- `versionCode` 15 and a `versionName` that says it's the upgrade (for example 2.0).
- A signed release bundle (`bundleRelease`) with the upload key (decision 7). Language splits are off since step 2, so the bundle installs English and Nepali on every phone; check that with `bundletool` before uploading.
- Google Play: internal testing track first, then a staged rollout (for example 10%, then 50%, then everyone), watching Crashlytics between stages.
- Update [architecture.md](architecture.md) (Android section) and the app's README, and set this plan's status.

## Manual checklist

Run after every step, in English and Nepali. Steps 0 to 4 use a recent Android (12 or newer); steps 5 and 6 also use Android 6 and Android 16.

**Setup:**

- **Server:** the browser test stack with demo data, its API on port 8001. From the repository root:

  ```bash
  docker compose -p ams-android -f frontend/react-project/e2e/compose.yml \
    -f mobile/access-management-app/local-server/compose.yml up -d --build --wait db redis web
  ```

  Stop it with the same files and `down -v`, which also throws the test data away.
- **Accounts** (test data from `asset_management_system/demo_data.py`, password `Contract-pass-123`):
  - caretaker of scheme *Contract EN*: phone number `9800000012`;
  - caretaker of scheme *Contract NEP*: phone number `9800000022`.

  Each scheme has cashbook entries, a component *Intake pipe* with one maintenance log, a tap with a battery reading and one day of usage (2025-08-01), and years from 2025-07-17.
- **App:** a debug build. It calls `http://10.0.2.2:8001/api/v1/`, which is the host's port 8001 as the Android emulator sees it. On a phone connected by USB, run `adb reverse tcp:8001 tcp:8001` and build with `-PamsApiBaseUrl=http://localhost:8001/api/v1/`.
- **Passcode:** the login screen takes digits only, so the demo password can't be typed there. Give both caretakers the passcode `1234` in the test stack (it only changes the test database):

  ```bash
  docker compose -p ams-android -f frontend/react-project/e2e/compose.yml \
    -f mobile/access-management-app/local-server/compose.yml exec -T web python manage.py shell -c \
    "from users.models import Users
  for u in Users.objects.filter(username__in=['care_en', 'care_nep']): u.set_password('1234'); u.save()"
  ```
- **Emulator** (used for the step 0 run; about 6 GB in `~/Library/Android/sdk`). Install the Android command-line tools in `~/Library/Android/sdk/cmdline-tools/latest`, then:

  ```bash
  SDK=~/Library/Android/sdk; export ANDROID_HOME=$SDK
  for p in platform-tools emulator "system-images;android-36;google_apis;arm64-v8a"; do
    $SDK/cmdline-tools/latest/bin/android --sdk=$SDK sdk install "$p"; done
  echo no | $SDK/cmdline-tools/latest/bin/avdmanager create avd -n ams-api36 \
    -k "system-images;android-36;google_apis;arm64-v8a" -d pixel_6
  $SDK/emulator/emulator -avd ams-api36 -no-snapshot &    # add -no-window to run it without a window
  $SDK/platform-tools/adb install -r mobile/access-management-app/app/build/outputs/apk/debug/app-debug.apk
  ```

  The emulated back camera works for the photo items, and `adb push` of any picture into `/sdcard/Pictures` gives the gallery something to pick.

  Every build in a fresh Docker container signs with a new debug key, so `adb install -r` over a build from another container fails with `INSTALL_FAILED_UPDATE_INCOMPATIBLE`. Run `adb uninstall com.prologic.assetManagement` first; that also removes the app's data.
- **Push notifications:** the test stack runs no Celery worker, so it sends none. Pushes must never go through the Firebase key committed in `pusher.py` (see *Known issues* in [architecture.md](architecture.md)). On the emulator (a `google_apis` image, not `google_apis_playstore`), a local test message reaches the app without Firebase:

  ```bash
  adb root
  adb shell pm grant com.prologic.assetManagement android.permission.POST_NOTIFICATIONS
  adb shell "am broadcast -n com.prologic.assetManagement/com.google.firebase.iid.FirebaseInstanceIdReceiver \
    -a com.google.android.c2dm.intent.RECEIVE --es from local-test --es google.message_id test-1 \
    --es gcm.n.e 1 --es gcm.n.title 'Test' --es gcm.n.body 'Local test'"
  ```

  Use the short `gcm.n.` keys: with `gcm.notification.` the app receives a message without a notification part and shows nothing (the step 0 run didn't notice, because the app crashed before that point). Quote the whole command, or `adb shell` splits texts with spaces. Give each message its own `google.message_id`. The permission line is needed on Android 13 and newer until step 5 asks for it; in the step 1 run no prompt appeared, and without the permission Android silently drops the notification.

  This checks the app's own handling (item 15). Whether a real push with the app closed is shown (item 14) still needs a Firebase project we own.
- **Update from the previous build** (from step 2): caretakers get each release as an update over the old app, with its database. To test that, sign both builds with the same debug key: make one keystore with the *older* image's `keytool` (`-storetype JKS -alias androiddebugkey -storepass android -keypass android`; JDK 11 can't read a PKCS12 file made by JDK 21) and mount it at `/home/circleci/.android/debug.keystore` in both builds. Install the old build, log in and load the cashbook and the taps, add a row the app never reads (`adb root`, then `sqlite3` on `/data/data/com.prologic.assetManagement/databases/asset_management_database`, for example a `Cashbook` row with type `MARKER`), install the new build with `adb install -r`, log in and open the cashbook. The row must still be there: Room calls `fallbackToDestructiveMigration`, so a failed schema check would silently empty the database instead of crashing.

**Items** (expected result after the dash):

1. Log in with each account — the home screen opens. The app has no log out: to switch accounts, restart it and tap *< Edit phone number* above the passcode.
2. Switch the language — all texts change, numbers show Devanagari digits in Nepali, and the choice survives a restart.
3. Cashbook: add an income and an expense, edit them, delete them — the list and the month totals follow each change.
4. Cashbook: close a month with a photo from the camera — the month shows as closed.
5. Maintenance: open the list and the component *Intake pipe* — the details and the existing log show.
6. Add a scheduled maintenance log with a camera photo, once with one total cost and once with the "extra cost" box ticked — both are saved (fixed on `fix/android-maintenance-log-water-test`).
7. Add an unscheduled log with a photo from the gallery — it's saved as an issue.
8. Edit a log, also in Nepali — the change is saved and the date stays right.
9. Water supply: save one day, then a range of days — a saved day shows its value when picked again.
10. Water test: save one day, then a range — both are saved.
11. Taps: the list shows the scheme's tap with its battery. The detail shows the battery, and the 30-day chart is empty because the demo data is from 2025.
12. Notifications tab: the list opens, with *New* and *Earlier* groups.
13. Offline: turn off the network and open the cashbook — the cached entries show, and a save gives a clear error.
14. Push with the app closed — it appears in the notification shade; tapping it opens the app. *(Needs Firebase, see above.)*
15. Push with the app open — it appears, and the app doesn't crash; a tap alert opens the Taps tab. *(Needs Firebase; on Android 12+ this is where the `PendingIntent` bug shows.)*

**Screenshots** (step 0, then compared in step 5): login, cashbook, add-income dialog, maintenance list, component detail, log dialog, water supply, water test, taps list, tap detail, notifications. Take all of them in English, and login, cashbook and tap detail in Nepali as well.

**Results** (one row per run):

| Step | Date | Device and Android version | Language | Result |
|---|---|---|---|---|
| 0 | 2027-01-02 | Emulator, Pixel 6 profile, Android 16 (API 36, `google_apis` arm64) | English and Nepali | 11 pass (2, 4, 5 and 12 with remarks); 3 and 13 fail; 15 crashes; 14 not conclusive |
| 1 | 2027-01-02 | Same emulator | English and Nepali | The items step 1 touches (1–6, 12–15) pass, 13 with a remark; 7–11 not repeated (no change there); 14 with a local message only |
| 2 | 2027-01-02 | Same emulator | English and Nepali | All 15 pass, 3 and 13 with remarks (two older bugs found, see below); 14 with a local message only; update from the step 1 build keeps the database |

**Step 0 run, per item** (*pass*, *fail* or *remark*; every bug below already existed before the upgrade):

1. *Pass.* Both accounts log in and see only their own scheme's data. There is no log out (see item 1).
2. *Remark.* Texts, month names and amounts switch to Nepali (रु ५००.०); dates and years keep Latin digits. **Bug:** after a restart in Nepali, the labels stay Nepali but the app asks the server for English (`/en/` in the URLs), so month names, categories and amounts show in English until you switch the language twice.
3. *Fail* (income only; expenses not tried). Adding and editing work, and the server has the right amount. **Bug:** after deleting the only entry of a month, it stays on screen until you switch months. The same bug shows old entries under another month: after a restart, *January 2027* listed the *August 2025* entries. Cause: `setUpListView` in `CashbookFragment` skips empty lists. Also, the edit dialog's title says "Add income".
4. *Remark.* The month closes and the server stores the photo. **Bug:** before the camera opens, the app asks for access to all photos, videos, music and audio, the storage permission step 1 removes. The *Close January* button stays visible until the screen reloads.
5. *Remark.* List and detail show. The list keeps saying "Log Entries: 0" after logs were added, while the detail shows 3.
6. *Pass.* Both the total cost (800) and the separate costs (100, 200 and 50, with `is_cost_seggregated` set) are saved with the camera photo. **Bug:** the server stores the interval in the log's `interval_unit`, which defaults to `Year`, while the app asks for days and never sends a unit. A missing interval gives a short toast with the server's error.
7. *Pass.* Saved as an issue, with the photo picked in Android's photo picker.
8. *Pass,* in English and Nepali. The Nepali dialog shows the date in Devanagari digits, and the server keeps `2027-01-02`.
9. *Pass.* One day and a range are saved; a saved day shows its value when picked again, and saving a range over it updates it.
10. *Pass.* One day and a range are saved, for this scheme only; saving over a day replaces it.
11. *Pass.* Tap, battery (3.90 V, ३.९० V in Nepali), no alerts, empty chart.
12. *Remark.* The list opens with a *New* group; the demo data has no older notifications for *Earlier*. The screen shows a leftover placeholder, "March 2021".
13. *Fail.* Offline, the app shows a *No internet!!* dialog for every request and an empty month; only the month that was last loaded online is kept. After a restart it doesn't get past the passcode without a connection. **Bug:** saving an income offline leaves the app on *Loading…*, even after the connection is back, until the app is closed; the entry is lost.
14. *Not conclusive.* With the local test message, the app is started for the message and crashes as in item 15. A real Firebase push may be shown by Firebase itself instead; that needs a Firebase project we own.
15. *Fail, as expected.* The app crashes with the `PendingIntent` error, open or in the background. Step 1 fixes it.

Working with the app through `adb`: the first tap on a date field or checkbox right after typing only closes the keyboard, and switching months takes about two seconds.

**Step 1 run, per item** (only the items step 1 touches; 7 to 11 weren't repeated):

1. *Pass.* Both accounts log in.
2. *Pass.* After switching to Nepali and a cold restart, the labels are Nepali and the requests use `/nep/` (`closed-month/en/` is fixed on purpose). A first login on a clean install, for a user whose server language is Nepali, restarts the app in Nepali without asking for the passcode again.
3. *Pass* (income). The edit dialog says "Edit income"; after deleting the month's only entry, the list is empty. The "No income" text only returns at the next reload.
4. *Pass.* The camera opens without a permission prompt; the month is closed and the server has the photo. The *Close January* button still stays until the screen reloads.
6. *Pass* (with 5). A log saved with a camera photo (no prompt) has `interval_unit` `Day` on the server; the detail and the list count it as soon as the dialogs close.
12. *Pass.* No "March 2021".
13. *Pass, with a remark.* Saving offline shows *No internet!!* and leaves the dialog with the entry as typed; after reconnecting, the same save goes through. An offline login shows the same error and returns to the passcode. Still true: offline, only the month last loaded is kept, and a cold start needs a connection to log in.
14. *Pass with a local message:* with the app's process stopped, the message starts the app and the notification is shown. A real push through Firebase is still open.
15. *Pass.* With the app open or in the background: no crash, the notification shows, and tapping it opens the app. It needed the notification permission granted by `adb` (see *Push notifications* above).

**Step 2 run, per item** (all items, because the whole toolchain changed; the step 2 debug build over the step 1 build, see *Update from the previous build*):

- **Update:** *Pass.* The step 1 build was installed, logged in, and had cached the cashbook and the tap; a marker row was added. After `adb install -r` of the step 2 build and a login, the marker row was still there, Room 2.8 wrote new rows into the same version 4 database (identity hash unchanged), and nothing crashed.

1. *Pass.* Both accounts log in; `care_nep`'s requests go to `contract-nep`.
2. *Pass.* Switching to Nepali changes texts and amounts (६२१); after a cold restart the labels are Nepali and the requests use `/nep/`.
3. *Pass, with a remark* (income and expense). Add, edit ("Edit income", "Edit expenditure") and delete work, and the month totals follow. **Older bug found:** income and expense entries that have the same id on the server overwrite each other in the app's cache (see *Found, not fixed* below), so an income disappeared from the list once expense 7 was cached.
4. *Pass.* The camera opens without a prompt; January 2027 is closed with the photo on the server. The *Close January* button still stays until the screen reloads.
5. *Pass.* List and detail show; the counts follow new logs.
6. *Pass.* A log with a total cost (300) and one with separate costs (100, 200, 50), each with a camera photo, both with `interval_unit` `Day`.
7. *Pass.* An unscheduled log with a photo from the photo picker is saved as an `Issue`.
8. *Pass,* in English (cost 310) and Nepali (320); the Nepali dialog shows २०२७-०१-०२ and the server keeps `2027-01-02`.
9. *Pass.* One day (1234) shows its value when picked again; a range over it (1 to 2 January, 800) updates it.
10. *Pass.* One day and a range, for this scheme only.
11. *Pass.* Tap, battery 3.90 V (३.९० V in Nepali), no alerts, empty chart.
12. *Pass.* The list opens with a *New* group.
13. *Pass, with a remark.* Saving offline shows *No internet!!* and keeps the dialog as typed; after reconnecting the same save goes through, so the step 1 fix still works with Fragment 1.5.1. Categories for the add dialog come from the server, so the dialog has to be opened online. **Older bug, narrowed down:** offline, the cached month shows while you stay on it, but after switching months every month shows an empty list, also the one that is cached, while the cache still holds its rows. The step 1 build does the same.
14. *Pass with a local message:* with the app force-stopped, the message starts it and the notification shows.
15. *Pass.* With the app open the notification shows without a crash, and tapping it opens `MainActivity`.

Android's crash log stayed empty for the whole run. The screenshots are in `mobile/access-management-app/build/step2/shots` (not committed).

**Found, not fixed** (both predate the upgrade; step 2 keeps the database schema unchanged on purpose):

- **Cashbook cache ids collide.** `Cashbook` in Room has the server's `id` as its only primary key, but incomes and expenses are numbered separately on the server. Saving the list of one type with `REPLACE` overwrites the other type's entry with the same number. The list on screen comes from the cache after every add, edit or delete, so entries go missing from a tab until the next full reload. A real scheme has overlapping ids all the time. The fix is a primary key of `id` and `cashbookType`, which is a new schema version (5) with a migration; it fits a separate fix branch or step 4.
- **Offline, switching months empties the list** (item 13), although the cache still holds the last month loaded. The cause isn't traced yet.
- Lint's `UnsafeIntentLaunch` on `updateAppLocale` (`MainActivity` restarts itself with the intent it was started with). Low risk: the intent always targets `MainActivity` itself. It's in the lint baseline.

Working with the app through `adb`: taps on the login dial less than about a second apart can be lost or land on the wrong key; tap one key at a time and check the screen.

## Order and size

| Step | Size | Main risk |
|---|---|---|
| 0 | small | — |
| 1 | small | none; fixes only |
| 2 | large | the K2 compiler and kapt → KSP |
| 3 | medium | AGP 9's DSL changes |
| 4 | medium | many libraries at once; grouped commits |
| 5 | medium | edge to edge on every screen |
| 6 | small, but depends on Play Console access | the upload key |

Steps 0 and 1 can start now. Step 1 is worth releasing on its own only if Play still accepted the old target, which it doesn't, so it waits for step 6 like the rest.

## Risks

- **Play Console access and the upload key** are outside this repo. Without them nothing can be released, whatever the code state. Check first (decision 7).
- **The K2 compiler and KSP** can reject code that Kotlin 1.5 and kapt accepted, especially around Hilt-injected classes and Room DAOs. Step 2 is split from step 3 so these errors show up on their own.
- **JDK 25:** Google doesn't name an upper JDK limit for AGP 9; JDK 25 is what other projects report working. Step 3 is the test; the fallback is JDK 21.
- **Room:** moving to KSP and a newer Room must not change the database schema; the migration test and the exported schema 4 catch that.
- **Edge to edge** can put content under the system bars on screens nobody checks. The step 0 screenshots and the checklist cover the main screens; dialogs need their own look.
- **Notification permission:** a caretaker who refuses it gets no tap alerts. The explanation before the prompt and the hint on the Taps tab are there for that.
- **Old phones:** minSdk 23 leaves Android 5 phones on the current version, which Google Play will no longer update.
- **Nepali:** the per-app language change touches every screen's text; every checklist run is done in both languages.
- **Firebase:** `google-services.json` belongs to the original developers' Firebase project, with the same ownership question as the committed key in [architecture.md](architecture.md). Pushes and Crashlytics keep working only as long as that project does.

## Sources

Checked on 2027-01-02:

- Google Play target API level requirements: <https://support.google.com/googleplay/android-developer/answer/11926878>
- AGP release notes, 9.4.0 (minimum Gradle 9.6.0, JDK 17) and 9.5.0 (API level 37): <https://developer.android.com/build/releases/agp-9-4-0-release-notes>, <https://developer.android.com/build/releases/agp-9-5-0-release-notes>
- AGP 9.0 release notes (built-in Kotlin): <https://developer.android.com/build/releases/agp-9-0-0-release-notes>
- What's new in Kotlin 2.5.0: <https://kotlinlang.org/docs/whatsnew25.html>
- Gradle compatibility matrix (running on Java 25 from Gradle 9.1): <https://docs.gradle.org/current/userguide/compatibility.html>
- Kotlin 2.3 (Java 25 bytecode): <https://kotlinlang.org/docs/whatsnew23.html>
- A project building with AGP 9.5.3, Gradle 9.9.4 and JDK 25: <https://github.com/teamforage/forage-android-sdk/pull/365>
- `cimg/android` with JDK 25 (v2026.11.3): <https://github.com/CircleCI-Public/cimg-android/pull/214>; the JDKs in `2026.12.1` were checked by running the image.
