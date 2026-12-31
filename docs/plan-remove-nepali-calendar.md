# Plan: remove the Nepali calendar from server, web app and Android app

**Status: all four steps implemented (2026-12-30); not yet released.** Step 4 is a separate commit (`65ef90b`). The plan was to deploy it only after the step 1–3 release, once no older Android versions are in use. **Decided 2026-12-31: steps 1–4 ship together with the TokenTap work** (every MQTT branch from phase 5 on contains step 4), so the new Android version is required from that release on. Written on 2026-12-30. See "Implementation notes" at the end for what was decided and where the implementation differs from the plan. Goal: no Bikram Sambat (BS) dates anywhere in the application. Wherever a date is modelled and used today, a date stays there, but it is the Gregorian date based on UTC.

## Summary

**The good news: stored data is already Gregorian.**
- Every Nepali date in the database sits next to a Gregorian `DateField`, and that Gregorian field is the one used for storing, filtering and constraints.
- The BS calendar lives only at the edges:
  - converting dates on the way in, for schemes set to `nep`;
  - converting them on the way out;
  - grouping reports by BS month;
  - the date pickers in the two apps.
- So no stored date needs converting. The work is mostly deleting code.

**What changes for users of schemes on the Nepali calendar**
- Dates are shown, entered and filtered as Gregorian dates (`YYYY-MM-DD`).
- Months in reports and in the cashbook are Gregorian months. History is regrouped too: a BS month runs from mid-month to mid-month, so the monthly figures for past periods change.
- Nepali as a language stays: translations, Devanagari digits, Nepali month names for Gregorian months, and the Nepali notification texts. Only the calendar goes.

**Size**

| Part | Files | Main pieces |
|---|---|---|
| Server (Django) | ~30 | `nepali-datetime` and about 15 helper functions; `system_date_format` branches in about 40 views and serializers; 7 `*_np` fields; BS month grouping in 5 reports; the cashbook "closed month" check |
| Web app (React) | ~62, 21 of which are one folder that can be deleted whole | A hand-written BS date picker used on 19 screens; BS month names; BS fiscal-year ordering in 5 charts; `date_np` shown in the cashbook tables |
| Android app (Kotlin) | ~24 | The `com.github.xyznaveen:pal` library (BS picker and conversion); `DateUtil.kt`; cashbook month navigation and the closed-months logic |

**Approach in four steps**
1. Switch every scheme to the Gregorian calendar. This is a data change, and the existing `en` code path is already fully Gregorian in all three codebases.
2. Release the apps without the BS code.
3. Remove the BS code from the server.
4. Drop the `*_np` columns.

Users see the change in step 1. Everything after it is clean-up that can go at its own pace.

## What exists now

Facts from a full search of the three codebases on 2026-12-30.

### Server

**The switch.** `WaterScheme.system_date_format` can be `en` ("ENGLISH-AD") or `nep` ("NEPALI-BS"), at `config_pannel/models.py:16-30`. It was renamed from `monthly_account_mgmt` in migration 0025. It is separate from:
- `Users.user_lang`, the user's language;
- the `<lang>` URL segment, which only switches digits and text.

**Fields holding Nepali dates.** Every one has a Gregorian twin on the same model.

| Model | Nepali field | Gregorian field |
|---|---|---|
| `WaterSupplyRecord` | `supply_date_np` | `supply_date` |
| `WaterTestResults` | `date_np` | `date` |
| `finance.Income` | `date_np` | `date` |
| `finance.Expenditure` | `date_np` | `date` |
| `maintenance.ComponentInfo` | `next_action_np` | `next_action` |
| `maintenance.ComponentInfoLog` | `maintenance_date_np` | `maintenance_date` |
| `telemetry.DailyUsage` | `date_np` | `date` |

Computed BS dates, not stored:
- `WaterScheme.get_np_tool_start_date`;
- `YearsInterval.get_np_start_date` and `get_np_end_date`;
- the never-called `get_tool_start_date`, `get_start_date` and `get_end_date`, which would fail if called because they read a field that was renamed long ago.

For `nep` schemes the `*_np` text is often the raw string the client sent, not a conversion of the Gregorian date.

**Conversion at the edges.**
- **Input.** For `nep` schemes these are read as BS and converted to Gregorian before saving or filtering:
  - request fields such as `date`, `apply_date`, `next_action`, `maintenance_date`, `supply_date`, `date_from`/`date_to`, `initial_date`, `tool_start_date` and `system_built_date`;
  - query parameters such as `date_from`/`date_to`, `year`/`month`, `start`/`end` and `this_month`.
- **Output.** The same fields are converted back to BS in the response. So for `nep` schemes the API's plain date fields carry BS strings, not Gregorian ones.
- The helpers that do this:
  - `asset_management_system/utils.py`: `nep_to_eng_full_date` and `convert_to_nepali_full_date`;
  - `convert_nep_date_to_english` (in `config_pannel/api/utils.py` and in `finance/api/utils.py`);
  - `get_month_range` (two copies);
  - `get_prev_year_month_np`, `get_month_range_in_list`, `get_equivalent_date`;
  - `add_nep_month` and `add_nep_year`;
  - the `'nep'` modes of `add_month_to_date` and `add_days_to_date`.

**Calendar logic beyond formatting.**
- **Reports grouped by BS month** (`*_np[:7]`):
  - `WaterSupplyReport`;
  - `WaterTestResultReport`;
  - `IncomeExpenditureReport`;
  - `MaintenanceCostReport`, actual and expected;
  - the expected cash-flow report, through `get_month_range_in_list`.
  
  The `en` branches group with the ORM's `__year`/`__month`.
- **The cashbook works in BS months for `nep` schemes:**
  - the month list and month totals;
  - "this month" and "previous month";
  - the closed-month check when an entry is created;
  - closing a month (`CashBookClosingMonth.date`);
  - the cashbook image per month.
- **Expected maintenance occurrences:**
  - `ComponentInfo.get_maintenance_cost` maps occurrences to BS months for `nep` schemes.
  - The next-action validation counts in BS years (`add_nep_year`).
- **Years for reports:** `YearsInterval` is already Gregorian. Each interval runs from `tool_start_date` to one year later. There is no BS fiscal year on the server.
- **Celery reminders:** the Nepali messages embed a BS date in their text.

**Already broken, near this code** (most of it disappears with the removal):
- `datetime` is shadowed in `config_pannel/api/views.py`, so `GetWaterResultsView` always fails.
- The `config_pannel` copy of `get_month_range` fails for month 12.
- `MonthExpenditureTotal` doesn't convert its `nep` dates.
- `maintenance/api/serializers.py:244` uses `date_list` instead of `data_list`.
- `CashBookClosingMonthSerializer.date_np` points to a field that doesn't exist.
- `alert_caretaker_for_maintenance_log_creation` can't run, and swallows its errors.

### Web app (React)

- **No Nepali npm package.** The BS calendar is hand-written in `src/components/React/Datepicker/` (21 files), including the conversion tables (1970–2100 BS).
- **Date pickers:** 19 screens choose between `NepaliDatePicker` and `EnglishDatePicker` with `system_date_format === "nep"`. The same form field then holds BS or AD.
- **BS month names:** `getMonthByLanguageAndScheme` gives them for `nep` schemes. There are two copies of the name lists, with different spellings.
- **Fiscal-year charts:** `getFiscalYearData` converts the year intervals with `BSToAD` and orders the months of 5 "this year" charts by BS month.
- **`date_np` in the cashbook tables:** 8 tables show `date_np` when the *UI language* is Nepali. This is keyed on the language, not on the scheme's calendar.
- **Other uses of `ADToBS`:**
  - The dashboard header shows today in BS.
  - The fallback "today" for API calls is BS. For the cashbook image request it is always BS, even for `en` schemes.
- **Bugs today:** BS strings are put through `formatDate()` or date arithmetic in three places.

### Android app (Kotlin)

- **Library:** `com.github.xyznaveen:pal` (via JitPack) provides the BS picker and the conversion. The English path uses it too, for Gregorian month names (`getMonthNameAd`).
- **Mode:** `system_date_format` from the login response is stored as `sysLanguage`. That is the same `LANGUAGE` enum as the UI language. It is only refreshed at login.
- **Where it matters:**
  - `util/DateUtil.kt`: every function branches on it.
  - `util/ViewUtil.kt` `showDatePicker`: BS picker or `MaterialDatePicker`.
  - `CashbookMapper`: `date` or `date_np` for display.
- **Cashbook:**
  - The month navigation steps a Gregorian calendar and then converts, so it can skip or repeat BS months.
  - The closed-months endpoint is hard-coded to `/nep/`.
  - The BS date is stored in a field called `dateEn`.
- **Local cache:** Room has one entity, `Cashbook`, with `fallbackToDestructiveMigration()`, so its schema can change freely.
- **Dates:** `java.util.Date`/`Calendar`/`SimpleDateFormat`, minSdk 21, no desugaring. So `java.time` is not available yet.
- **Bugs today:**
  - The BS picker crashes on cancel (`TODO()`).
  - The English month is off by one in `getDateFromYearAndMonth`.
  - The app pads BS dates differently from the server.
  - `MaterialDatePicker`'s UTC millis are formatted in the device time zone.
- **Tests:** none.

## What "based on UTC" means here

The application has two kinds of time values. The rule is the same for both: no calendar conversion, and UTC as the reference.

| Kind | Examples | Rule |
|---|---|---|
| **Moments** (`DateTimeField`) | `created_at`, `NotificationStore.created_date`, `Reading.event_at`, `Alert.opened_at` | Already stored in UTC (`USE_TZ = True`, `TIME_ZONE = 'UTC'`). The API sends them as ISO 8601 with `Z`. Clients parse them as UTC; they no longer pass through a BS formatter. |
| **Calendar days** (`DateField`) | `Income.date`, `supply_date`, `apply_date`, `next_action`, `maintenance_date`, `tool_start_date`, `YearsInterval.start_date` | Plain Gregorian dates, `YYYY-MM-DD`, stored and sent as they are. A day a user picks is that day; there is no time-zone shift. Where the system has to decide "today" or which day a moment falls on, it uses the **UTC date**. |

Consequences to accept:
- **"Today" on the server** (default month, `date.today()`, reminder dates) is the UTC date. It already is, because the server runs in UTC. In Nepal (UTC+5:45) the UTC date is still yesterday between 00:00 and 05:45 local time.
- **The apps** must also take "today" and the month in UTC, and must stop shifting picked dates through the device time zone. Android's `MaterialDatePicker` already returns UTC midnight; format it in UTC. In React, use `getUTC*` or an ISO date string, not local `Date` getters.
- **Telemetry daily volume:** decide whether days are UTC days or local days in the scheme's time zone (see decision 1).

## Decisions to make

| # | Question | Options | Recommendation |
|---|---|---|---|
| 1 | Day boundaries for telemetry (`DailyUsage`, the readings filter, "today's litres") | (a) UTC days, consistent with the rest; (b) keep each scheme's local days (`WaterScheme.timezone`) | **(a) UTC**, as asked. In Nepal a "day" of tap use then runs 05:45–05:45 local time, which splits the evening peak less than midnight would. `WaterScheme.timezone` can then go too. If local days are preferred, (b) is not a Nepali calendar and can stay. |
| 2 | Closed cashbook months of `nep` schemes. They were closed per BS month, which runs mid-month to mid-month in Gregorian terms. | (a) keep everything up to the end of the last closed BS month locked, and close Gregorian months from then on; (b) reopen and let caretakers close again in Gregorian months | **(a)**. Store it as a "closed up to" date per scheme: the Gregorian last day of the last closed BS month. The closed-month check then becomes `date <= closed_up_to`. The first Gregorian month after the switch is partly locked. |
| 3 | What decides the default category names ('पानी बिक्री', 'मर्मतसम्भार') and the Nepali digits, now keyed on `system_date_format` | (a) the `<lang>` URL segment, which is already the language switch; (b) a new `WaterScheme.language` | **(a)**. It needs no new field, and it matches how digits work today. |
| 4 | How long the API keeps sending `date_np` | (a) until the web and Android apps no longer read it; (b) remove it at once | **(a)**, filled with the Gregorian date as a compatibility value. Older apps then keep working and show the Gregorian date. |
| 5 | Should `nepali-datetime` stay for anything? | — | **No.** The uncommitted migration `0065_nepali_text_for_new_calendar.py` (from the Python/Django upgrade work) rewrites `*_np` text for a new library version. If this plan goes ahead it isn't needed: drop it rather than ship it, and drop the library from that plan's package list. |

## Steps

### Step 0: safety net

- Extend the API contract tests (`asset_management_system/test_api_contract.py`, part of the Django upgrade plan's step 1) with the target behaviour for a former `nep` scheme. That means Gregorian dates in and out, and Gregorian months in the reports.
- Record the current reports of every production `nep` scheme: monthly figures per BS month, closed months and open cashbook months. That way the regrouping can be explained and checked afterwards.
- List the production schemes that use `nep`, and the Android app versions in use. The app reads the calendar setting only at login: access tokens last 10 days and refresh tokens 100.

### Step 1: switch every scheme to the Gregorian calendar (server, data only)

The existing `en` code path is already Gregorian in all three codebases, so this one change makes the whole system Gregorian for users.

- **Data migration:**
  - Set `system_date_format = 'en'` for every scheme.
  - Fill the "closed up to" date from decision 2.
  - Its reverse sets the old values back.
- **Default for new schemes:** make `en` the only choice in the admin form (`WaterSchemeForm`) and in `WaterSchemeSerializer`. Ignore an incoming `nep`.
- **Guard against old clients.** An Android app that logged in before the switch still has `nep` cached and keeps sending BS strings such as `2082-09-15`. The server would read that as year 2082 AD.
  - Reject any date with a year from 2060 onwards, with a 400 asking the user to log in again (or update the app).
  - Real dates in this application are decades away from 2060. BS years are currently around 2082.
  - Remove the guard in step 4.
- **Communication:** caretakers of former `nep` schemes see Gregorian dates and months from that moment. Tell them beforehand, in Nepali, together with what happens to closed months.

**Done when:**
- Every scheme is `en`.
- The contract tests from step 0 pass.
- An old app that is logged in gets a clear 400 instead of storing a wrong date.
- After logging in again it works with Gregorian dates.

### Step 2: release the apps without the BS calendar

**Web app (can go together with step 1, because the server switch makes the BS paths dead):**
- Delete `src/components/React/Datepicker/` (21 files) and use `EnglishDatePicker` on the 19 screens. Remove the `system_date_format === "nep"` branches.
- Use Gregorian names in `getMonthByLanguageAndScheme`: `ENG_MONTHS_IN_NEP` for Nepali UI text, English otherwise.
  - Rename it to `getMonthName(month, language)`.
  - Remove `NEP_MONTHS_IN_NEP`, `NEP_MONTHS_IN_ENG` and the copies in `Dateconverter.ts`.
- `getFiscalYearData`: drop the `BSToAD` branch. Month order follows the Gregorian year interval.
- **"Today":**
  - `getDefaultDate` returns today's UTC date.
  - The dashboard header shows the UTC date.
  - The cashbook image fallback no longer uses `ADToBS`.
- **Cashbook tables:** the 8 tables show `date`, in Devanagari digits when the UI language is Nepali. They no longer use `date_np`.
- **Calendar setting:** remove the field from the scheme form (`GeneralInfo`), `SYSTEM_DATE_FORMAT_OPTIONS` and the tooltip `home:sdf`. Fix the update call that passes `system_date_format` as the `{lang}` URL segment.
- **Bugs fixed along the way:** `formatDate()` and date arithmetic on BS strings (`UseBased/Form.tsx`, `GeneralInfo`, `SupplyVisualization`).
- **Keep:** i18n, Devanagari digits and the Mukta font.

**Android app:**
- **Dependency:**
  - Remove `com.github.xyznaveen:pal` (`Dependencies.kt`, `Versions.kt`, `app/build.gradle.kts`).
  - Remove JitPack too, if nothing else needs it.
  - Remove the unused `ghadi` imports and the orphan `fragment_nepali_calendar_dialog.xml`.
- **`DateUtil.kt`:**
  - Every function becomes Gregorian and UTC-based: one `SimpleDateFormat("yyyy-MM-dd")` with `TimeZone.getTimeZone("UTC")` for server dates.
  - Month names come from `DateFormatSymbols` for the UI locale. That replaces `getMonthNameAd`, so `ne` gives Nepali names for Gregorian months.
  - Fix the off-by-one month in `getDateFromYearAndMonth`.
- **`showDatePicker`:** always `MaterialDatePicker`, with the selection formatted in UTC.
- **Calendar mode:**
  - Remove `sysLanguage`/`sysDateFormat` handling (`LoginFragment`, `Storage` key `sys_locale`, `AssetManagementApp`).
  - Leave `LANGUAGE` for the UI language only.
  - Ignore `system_date_format` in the login response.
- **Cashbook:**
  - `CashbookMapper` always uses `date`.
  - Drop `dateNep` from the DTOs and from the `Cashbook` entity, and bump the Room version (the destructive migration rebuilds the cache).
  - Month navigation steps Gregorian months.
  - Closed months: call `income-expense/closed-month/{lang}/` instead of the hard-coded `/nep/`, and compare Gregorian months, or the "closed up to" date from decision 2.
- **Notification time:** parse `created_date` as UTC (configure Gson's date format) and show it as a UTC date.
- **Tests:** add unit tests for `DateUtil`. There are none today.
- **Release:** a forced update for users of former `nep` schemes, if the app has such a mechanism. Otherwise the server guard from step 1 covers them.

**Done when:** neither app contains BS conversion, BS month names or a calendar switch; the web app builds and the Android app builds and passes its new `DateUtil` tests.

### Step 3: remove the BS calendar from the server

- **Library and helpers:**
  - Delete `nepali-datetime` from `requirements.in` / `requirement.txt`.
  - Delete the helpers: `nep_to_eng_full_date`, `convert_to_nepali_full_date`, both `convert_nep_date_to_english`, both `get_month_range`, `get_prev_year_month_np`, `get_equivalent_date`, `add_nep_month`, `add_nep_year`.
  - Remove the `'nep'` mode of `add_month_to_date`/`add_days_to_date` and of `get_month_range_in_list`.
- **Branches:** remove every `system_date_format == 'nep'` branch and keep the `en` branch. This covers `config_pannel` (forms, views, API views and serializers), `finance` (serializers and views), `maintenance` (models, serializers and views) and `telemetry/api/views.py`. Several `nep` branches in maintenance are already identical to `en`.
- **Reports:** group with the ORM's `__year`/`__month`, as the `en` branches already do. Months that fall in a year interval come from the Gregorian `get_month_range_in_list`.
- **Cashbook:** closing and the closed-month check use the "closed up to" date (decision 2) or Gregorian months.
- **`*_np` fields:**
  - Stop writing them in serializers, the `create_expense` signal and the supply/test-result create code.
  - Make them nullable for the time being; step 4 drops them.
  - Responses keep `date_np` with the Gregorian date until the clients no longer read it (decision 4).
- **Calendar setting:**
  - Remove `system_date_format` from the models' choices and serializers.
  - The mobile login keeps returning `"system_date_format": "en"` for old app versions until step 4.
- **Language keys:** category names and digits follow the `<lang>` URL segment (decision 3). The calendar setting no longer decides them.
- **Notification texts:** the Celery reminders' `message_np` texts show the Gregorian date, in Devanagari digits.
- **Admin:** the scheme list and update pages show the Gregorian `tool_start_date` and `system_built_date`.
- **Telemetry:**
  - `_parse_date` accepts only ISO dates.
  - Remove the BS wording from the OpenAPI descriptions and the module docstring.
  - Remove `DailyUsage.date_np` from the serializer and the admin.
  - If decision 1 is UTC, local days become UTC days in `telemetry/api/views.py` (`local_today`, `local_day_start`) and in the phase 5 rollup plan.
- **Tests:**
  - Remove `test_nepali_dates_for_nep_schemes` and the `date_np` fixtures.
  - Add tests that BS-looking dates are rejected, and that reports group by Gregorian month.
  - Update the recorded API contract: about 150 `date_np` occurrences, and the plain date fields of the former `nep` scheme.
- **Fix the bugs listed under "Already broken"** that remain after the removal, at least the shadowed `datetime` in `config_pannel/api/views.py`.

**Done when:**
- `grep -ri "nepali_datetime\|system_date_format\|_np\b" backend` finds only the migrations, the language fields `title_np`/`message_np`, and the temporary compatibility fields.
- All tests pass, including the updated contract.

### Step 4: clean up

Only start this once the apps from step 2 are the ones in use: no logins from older Android versions for, say, the 100-day refresh-token lifetime.

- **Migrations:**
  - drop `supply_date_np`, `date_np` (three models), `next_action_np`, `maintenance_date_np`, `DailyUsage.date_np` and `system_date_format`;
  - drop `WaterScheme.timezone` too, if decision 1 is UTC.
- **API:** remove the compatibility fields (`date_np` in responses, `system_date_format` in the login response) and the step 1 guard.
- **Docs:** update `architecture.md`, `architecture-iot.md`, `plan-mqtt-ingestion.md` (`date_np`, BS query parameters, local days) and the user manual.

## Implementation notes (2026-12-30)

Steps 1 and 3 were done together on the server, in one change, with step 2 for the web app and the Android app.

**Decisions taken**
1. **Telemetry days are UTC days.** `telemetry/api/views.py` uses `today()` and `day_start()` in UTC; `WaterScheme.timezone` is no longer used by telemetry. The phase 5 rollup must also use UTC days.
2. **Closed months: no "closed up to" date needed.** The closed-month lock in the income and expenditure serializers reads `Income/Expenditure.closed_date`, which nothing ever writes, so that lock has never worked. The closing view (`CloseIncomeExpenseView`) already stored the Gregorian day of the picked BS date in `CashBookClosingMonth.date`. Existing rows therefore stay as they are; the apps read them as Gregorian months. A month closed in BS shows as the Gregorian month that contains the day it was closed on.
3. **Category names and digits follow the `<lang>` URL segment.**
4. **`date_np` is removed from the responses now** (asked for by the product owner), not kept as a compatibility value. So are `next_action_np` and `maintenance_date_np` in the maintenance cost calculations. The web app and the new Android app no longer read them; an older Android app shows an empty date where it read `date_np`.
5. **`nepali-datetime` is gone.** Migration `0065_nepali_text_for_new_calendar` was already committed, so it is kept as a no-op (and its test removed) instead of being deleted, to keep the migration history consistent.

**Server**
- Migration `config_pannel/0066_gregorian_calendar_only` sets every scheme to `en` and makes `system_date_format` a fixed, non-editable `en`. The mobile login still returns `"system_date_format": "en"`.
- `*_np` columns are nullable and no longer written (`config_pannel/0066`, `maintenance/0047`, `telemetry/0004`). Step 4 drops them.
- The guard is `asset_management_system/middleware.py`: on `/api/` paths it answers 400 for any date or `year` from 2060 onwards in query parameters, JSON bodies and form bodies. `next_action` is exempt, because a far-off maintenance date can be after 2060 and is always sent with `apply_date`.
- The Celery reminders show the Gregorian date in Devanagari digits.
- Removing the star import in `config_pannel/api/views.py` fixed the shadowed `datetime`: the water supply and test result `get` views no longer crash on `date_to`.
- Tests: `asset_management_system/test_gregorian_dates.py`. The API contract was checked against a recording made before the change and then re-recorded. For the English scheme the only differences were the removed `*_np` fields and some 500s that no longer happen.

**Android app**
- The changes listed in step 2. `DateUtil` is Gregorian and UTC-based, with unit tests (`DateUtilTest`) under four time zones; the Room version is 3. The closed-month call uses `income-expense/closed-month/en/` and matches on year and month.

**Web app**
- The changes listed in step 2. Also: the Devanagari zero in `ENG_NEP_NUMBERS` was a Latin `o`. It now shows as `०`, which matters now that dates are shown in Devanagari digits.

**Step 4**
- Migrations `config_pannel/0067`, `finance/0015`, `maintenance/0048` and `telemetry/0005` drop `system_date_format`, `WaterScheme.timezone` and all `*_np` date columns. Back the `*_np` columns up first if the BS text may be wanted later.
- The login response no longer has `system_date_format`, the scheme API no longer has `system_date_format` and `timezone`, and the BS guard middleware is gone. An app from before the switch, still in use at that point, would send BS dates that are stored as Gregorian dates far in the future.
- `django-timezone-field` stays: `django-celery-beat` needs it, and migration 0063 imports it.
- The configuration user manual (`.docx`) no longer describes the "System Date Format" setting. Its PDF still has to be exported again from Word, and a screenshot on the same page still shows the field.

## Data

- **No stored date changes.** All Gregorian `DateField`s already hold the day the user picked.
- **The `*_np` columns are dropped in step 4.** Back them up first if anyone may want the BS text later. It can also be recomputed from the Gregorian date with any BS converter.
- **History regrouping:**
  - Monthly figures for former `nep` schemes move from BS months to Gregorian months.
  - Totals per year interval don't change, because the intervals are already Gregorian.
  - Totals per month do.
- **Closed months:** stay as they are; see the implementation notes.

## Risks

- **Old Android apps sending BS strings.** Covered by the step 1 guard, which returns a clear error instead of storing a wrong date. Without the guard, a BS date like 2082-09-15 would be stored as a Gregorian date 56 years in the future.
- **Users used to BS months.** Caretakers of `nep` schemes plan in BS months. Explain the change in Nepali, and check with the scheme operators that they accept it before step 1.
- **Reports that look different.** A month's total for a former `nep` scheme no longer matches what was printed before. Keep the step 0 recordings to explain the differences.
- **The Python/Django upgrade (uncommitted work on this branch)** touches the same code:
  - It pins `nepali-datetime` 1.0.8.5 and adds migration 0065.
  - Decide the order of the two pieces of work: if this plan goes first, the upgrade has one dependency fewer and doesn't need 0065.
- **"Today" in UTC** is a day behind in Nepal for the first 5 h 45 min of each day. That's acceptable for entering and listing, but default "this month" views at the start of the month show the previous month for those hours.
