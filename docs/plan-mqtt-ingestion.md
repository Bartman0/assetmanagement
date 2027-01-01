# Plan: ingest TokenTap telemetry over MQTT

**Status (2027-01-01): all phases (0–8) built, not deployed. 0–5 and 8 are tested against the simulator. 6 is built and unit-tested but not yet tried on a device. 7 is exercised by the web app's browser smoke run with one demo tap (list and detail), but the map, alerts and a chart with data haven't been seen in a browser. Not yet run against Practica's broker, which delivered no messages in phase 0 (question 9). None of it is on `master` yet.** This plan turns [architecture-iot.md](architecture-iot.md) into work we can build. Where the two disagree, this plan is newer: it uses the connection details we now have and the fact that devices currently send `ts = 0`.

## Summary

**Code we add**

- A new Django app, `telemetry`, in `backend/asset-management-tool/telemetry/`. It holds:
  - the models;
  - a pure message parser with unit tests;
  - the ingest command `manage.py run_mqtt_ingest`, which uses `paho-mqtt` with MQTT 5, TLS and a client certificate;
  - Celery tasks for latest values, alerts, a silence check and the daily rollup;
  - Django admin pages for assigning devices to schemes;
  - read endpoints under `/api/v1/telemetry/`.
- A new compose service, `mqtt-ingest`. It runs on the backend image, and exactly one instance runs.
- One fix to existing code. Saving a water supply record currently updates other schemes' records for the same date, and it has to be scoped to the user's own scheme.
- In the Android app:
  - a new `tap` feature package: Retrofit service, repository, Room cache, list and detail screens and a bottom-navigation entry;
  - small changes to the supply screen and the notification list.

**Data that changes**

- Every message from a device registered to one of our schemes becomes a row in a new readings table. Messages from other devices are counted but not stored.
- Each message gets an event time. When `ts` is not a usable timestamp, which right now is always, the event time is the moment the ingest service received the message. Every row records which of the two it used.
- For schemes that are switched to "supply measured by taps", a daily rollup writes the day's tap volume to the existing `WaterSupplyRecord` table as `is_daily = True`, `source = telemetry`. Caretakers no longer have to enter it by hand.
- Tap alerts (low battery, not charging, silent, moved) become ordinary `NotificationStore` rows with `notf_type = "tap_alert"`, and they are pushed through the existing Firebase topic.
- `Income` stays as it is in this plan. Token revenue comes in when tokens are sold, not when water is dispensed, so dispense counts don't belong in the cashbook (see *Decisions*).

**Database structure**

- 5 new tables:
  - `telemetry_device`;
  - `telemetry_reading`;
  - `telemetry_latestvalue`;
  - `telemetry_dailyusage`;
  - `telemetry_alert`.
- 2 changed tables:
  - `config_pannel_waterscheme` gets `supply_from_telemetry` (and `timezone`, dropped again in `config_pannel/0067`);
  - `config_pannel_watersupplyrecord` gets `source` and a unique constraint on `(water_scheme, supply_date)`.
- 2 seeded `django_celery_beat` tasks.
- Everything else stays the same.

**How the Android app uses it**

- A new **Taps** tab lists the scheme's taps. For each tap it shows:
  - status (OK, low battery, silent);
  - last seen;
  - battery;
  - signal;
  - litres dispensed today.

  A detail screen shows the last 30 days.
- The supply screen shows the measured daily volume, marked *measured by TokenTap* and read-only, instead of asking the caretaker to type it.
- Tap alerts arrive as push notifications, the same way reminders do today, and show in the notification list with their own icon.

## What we know now

From Practica's topic documentation, plus the MQTTX configuration used to connect (`mqttx-cli-options.json`):

| Item | Value |
|---|---|
| Protocol | MQTT **5** over TLS (`mqtts`) |
| Authentication | **Client certificate** (`practica-reader.crt` and `.key`). The server certificate is checked against Practica's own CA (`trust-anchor.pem`), not a public CA. |
| Host and port | Known; they live in the untracked MQTTX config and will go into `.env.mqtt`. They aren't written here because this repo is public. |
| Subscription | `t/post1/prac1/#`, QoS 1 |
| Session | Persistent: clean start off, session expiry 3600 s. The broker keeps our messages for at most one hour while we're disconnected. |
| Topic | `t/post1/prac1/d/{device-id}/{tel\|st}/{name}` |
| Body | `{"v":1,"ts":…,"sid":"…","val":…}` |
| `ts` | **Always `0` in the messages seen so far.** |

## Event time when `ts` is 0

The broker doesn't timestamp messages, and neither does MQTT 5. When `ts` is unusable, the only time we have is when we received the message. Rules:

1. **Usable `ts`.** `ts` counts as a real device time if it falls on or after 2024-01-01 and is no more than 5 minutes ahead of `received_at`. Then `event_at = ts` and `event_at_source = "device"`.
2. **Unusable `ts`.** If `ts` is `0`, missing, earlier than 2024-01-01 or more than 5 minutes ahead of `received_at`, then `event_at = received_at` and `event_at_source = "received"`. The original `ts` is always kept in `ts_raw`.
3. **`received_at` is when our service received the message**, in UTC, stamped in `on_message` before anything else runs. It is not the database insert time.
4. **Mark backlog as delayed.** After a reconnect the broker delivers up to an hour of queued messages in one burst, and they all get almost the same `received_at`. Messages that arrive within 30 s of a reconnect that resumed a session (`session_present = True`) get `delayed = True`. Rollups still count them. Their exact time is uncertain, which only matters near midnight, and alerts ignore them.
5. **Duplicates.** With QoS 1 the broker can deliver a message twice.
   - Rows with a device time: a partial unique index on `(device, sid, name, ts_raw)` where `event_at_source = 'device'` makes the second insert a no-op.
   - Rows with a received time have no key to deduplicate on, so the rollup has to tolerate duplicates. That works because `tach` is a cumulative counter (confirmed by Practica): the day's volume is the counter's increase over the day, and a repeated value adds nothing.
6. **Day boundaries** are UTC days. (This plan first used the scheme's time zone, `WaterScheme.timezone`; docs/plan-remove-nepali-calendar.md switched to UTC and dropped the field.)

Once Practica fills `ts`, rule 1 starts applying by itself. No code or data change is needed.

## Database changes in detail

### New tables (`telemetry` app)

**`Device`**

| Field | Notes |
|---|---|
| `device_id` | UUID, unique. Taken from the topic. |
| `water_scheme` | FK to `WaterScheme`, nullable. Null means the device is known but not assigned. |
| `label` | Name shown in the apps, e.g. "Tap at school". |
| `litres_per_token` | Float, default 20. |
| `is_active` | Bool. |
| `first_seen_at`, `last_seen_at` | |
| `home_lat`, `home_lon` | Float, nullable. Where the tap is installed, for the *moved* alert. Set from the first position; clearing both in the admin makes the next position the new home. Added in phase 3. |
| `created_at` | |

**`Reading`**: one row per message.

| Field | Notes |
|---|---|
| `id` | BigAutoField |
| `device` | FK, without its own index (the `(device, name, event_at)` index covers it) |
| `sid` | UUID |
| `kind` | `tel` or `st` |
| `name` | max 32 characters |
| `value` | Float, nullable |
| `value_text` | Text, max 64 characters, for values that aren't numbers, such as status strings |
| `format_version` | Small integer; the message's `v` |
| `ts_raw` | BigInteger, nullable when `ts` is missing |
| `received_at` | |
| `event_at` | |
| `event_at_source` | `device` or `received` |
| `delayed` | Bool |

Indexes:
- `(device, name, event_at)`;
- the partial unique index described above.

**`LatestValue`**: the most recent value per device and name, so the apps don't have to scan `Reading`.

| Field | Notes |
|---|---|
| `device`, `kind`, `name` | Unique together. `kind` is included in case a name occurs under both `tel` and `st`. |
| `value`, `value_text` | As in `Reading` |
| `event_at` | |
| `updated_at` | |

**`DailyUsage`**: one row per device per UTC day (docs/plan-remove-nepali-calendar.md, decision 1).

| Field | Notes |
|---|---|
| `device`, `date` | Unique together |
| `date_np` | No longer written; dropped with the other `*_np` columns (docs/plan-remove-nepali-calendar.md, step 4) |
| `counter_start`, `counter_end` | |
| `dispenses` | |
| `litres` | |
| `complete` | False if the device was silent for part of the day or the counter reset. |

**`Alert`**: keeps track of which alerts are open, so the same condition doesn't push a notification on every message.

| Field | Notes |
|---|---|
| `device` | |
| `kind` | `low_battery`, `not_charging`, `silent` or `moved` |
| `opened_at`, `resolved_at` | |
| `notification` | FK to `NotificationStore`, nullable |

At most one open alert per `(device, kind)`, enforced with a partial unique index.

### Changes to existing tables

| Table | Change | Migration notes |
|---|---|---|
| `WaterScheme` | ~~Add `timezone`~~: added in 0063, dropped in 0067 when telemetry days became UTC days. | — |
| `WaterScheme` | Add `supply_from_telemetry` (Bool, default False). | Opt-in per scheme. |
| `WaterSupplyRecord` | Add `source` (`manual` or `telemetry`, default `manual`). | All existing rows become `manual`. |
| `WaterSupplyRecord` | Add a unique constraint on `(water_scheme, supply_date)`. `is_daily` is left out on purpose: the caretaker's save code finds a scheme's record by date alone and reads it back with `.get()`, so it already assumes one record per scheme and date. With `is_daily` in the key, a telemetry record and a manual range record could exist side by side and break that save. | Migration `0064` checks for duplicates first. If it finds any, it stops and lists them instead of deleting data. The scoping bug fixed in Phase 0 can have created duplicates or moved rows to the wrong scheme. |
| `NotificationStore` | No schema change. New `notf_type` value `"tap_alert"`. | `title` is limited to 50 characters, so alert titles stay short. |
| `django_celery_beat` | Data migration seeds two `PeriodicTask` rows: `telemetry.silence_check` (every 15 min, migration `telemetry/0003`, phase 3) and `telemetry.daily_rollup` (hourly, see phase 5). | Seeding also fixes part of the existing "beat schedule not seeded" issue for these tasks. |

**Size.** At about 6 values every 15 minutes, a device produces roughly 210,000 `Reading` rows a year. That is fine for plain Postgres. A retention task deletes raw readings older than 13 months, and `DailyUsage` keeps the history.

## Work, in order

Each phase can be merged on its own and leaves the system working.

### Phase 0: groundwork

- Add `mqtt/`, `mqttx-cli-options.json`, `*.key`, `*.crt`, `*.pem` and `.env.mqtt` to `.gitignore`. The repo is public.
- Record one day of real traffic for our devices to a file, for example with MQTTX CLI or `mosquitto_sub -v`. That shows:
  - which names and `st` values occur;
  - how often each one comes in;
  - whether `tach` only goes up;
  - whether `sid` differs per name.
- Fix the scheme scoping bug in `CreateWaterSupplyRecordSerializers.create` (`config_pannel/api/serializers.py:659-670`). It filters `WaterSupplyRecord` on `supply_date` only, and then calls `update(**validated_data)`, where the validated data includes `water_scheme`. So when a caretaker saves a record, every other scheme's record on that date is moved to the caretaker's scheme. Filter on `water_scheme` as well. This must land before phase 5 writes to the same table.

**Done when:** the secret files no longer show as untracked; a sample file exists and its findings are noted in this plan; a test proves that saving a record for scheme A leaves scheme B unchanged.

**Progress (2026-12-13):**

- **Ignore rules: done.** `mqtt/`, `mqttx-cli-options.json`, `.env.mqtt`, `*.key`, `*.crt` and `*.pem` are ignored, and `mqttx-cli-options.json` is no longer tracked.
- **Scoping bug: fixed.** `CreateWaterSupplyRecordSerializers.create` only looks at the caretaker's own scheme. `config_pannel/tests.py` has three tests:
  - one day;
  - a date range;
  - updating an existing record of the scheme itself.

  All three failed on the old code and pass on the fix. Run them with:
  ```sh
  docker compose run --rm --no-deps -v "$PWD/backend/asset-management-tool:/asset-management-tool" web python manage.py test config_pannel
  ```
  `db` must be running for this.
- **Recording: running.** `tools/mqtt_record.py` records with a clean session and its own client ID, so it doesn't take over the persistent session of MQTTX or the ingest service. Every message is written to a JSON Lines file under `mqtt/recordings/` (gitignored), stamped with its receive time. Commands:
  ```sh
  uv run tools/mqtt_record.py record --options mqttx-cli-options.json --duration 24h
  uv run tools/mqtt_record.py summarize mqtt/recordings/<file>.jsonl
  ```
  The summary covers which names occur, their value ranges, intervals, `ts`, `sid` consistency, and whether `tach` ever goes down.
- **First recording: no messages.** It ran from 16:18 UTC on 2026-12-13 to 21:35 UTC on 2026-12-14. The laptop slept for about 5 hours of that, so the recorder was connected and awake for about 22 hours.
  - Every one of its 24 connections was accepted, and every subscription was granted at QoS 1.
  - It received **0 messages**.
  - All the disconnects happened within minutes of the laptop going to sleep or waking up, so the broker didn't cause them.

  There are three possible explanations:
  - no devices are publishing at the moment;
  - the broker grants the subscription but doesn't deliver to our certificate or this client ID (Mosquitto, for example, grants a subscription that its ACL then silently blocks);
  - the messages seen earlier in MQTTX were held from before, not live traffic.

  Phase 0 stays open until Practica answers question 9. After that, run the recording again on a machine that doesn't sleep.

### Phase 1: `telemetry` app and models

- `python manage.py startapp telemetry` and add it to `INSTALLED_APPS`.
- Add the models and migrations described above, and the two new fields on `WaterScheme` and `WaterSupplyRecord`.
- Django admin for `Device`, with a filter on "unassigned" so a superuser can assign new devices to a scheme and give them a label.

**Done when:** migrations run on a copy of production data; a device can be assigned in `/admin`.

**Progress (2026-12-29), on branch `feature/mqtt-phase1`:**

- **`telemetry` app: done.** It has the five models from *Database changes in detail*, and migration `telemetry/0001_initial` creates the partial unique indexes for duplicate readings and for open alerts. A few details differ from the first version of this plan, and the tables above now show them:
  - `Reading` and `LatestValue` have a `value_text` column, because status values may be strings;
  - `ts_raw` may be empty;
  - `LatestValue` is unique per device, `kind` and `name`;
  - `Reading.device` has no separate index.
- **Existing tables: done.**
  - Migration `config_pannel/0063` adds `WaterScheme.timezone` (default `Asia/Kathmandu`), `WaterScheme.supply_from_telemetry` and `WaterSupplyRecord.source`.
  - Migration `0064` adds the one-record-per-scheme-and-date constraint, after checking for duplicates.
  - `config_pannel/0067` drops `timezone` again: telemetry days are UTC days (docs/plan-remove-nepali-calendar.md).
  - The scheme form and admin page show both new fields.
- **Admin: done.**
  - Devices have an *assigned to a scheme* filter, can be searched on part of their UUID or on their label, and get their scheme and label edited straight from the list. A device ID can be typed in when registering a device ahead of time, but not changed afterwards.
  - Readings, daily usage and alerts are read-only.
- **Tests:** 25 in total, run with `python manage.py test config_pannel telemetry`. They cover the constraints, assigning a device in the admin, the unassigned filter combined with search, the scheme API and form, and the duplicate check in migration `0064`.
- **Still open:** the migrations have only run on an empty database. Before deploying, run the duplicate query in `config_pannel/migrations/0064_supply_record_one_per_scheme_day.py` on a copy of production, and clean up any duplicates it finds.
- **Moved to later phases:** seeding the two `PeriodicTask` rows moves to phases 3 and 5, because the tasks they point to don't exist yet.

### Phase 2: ingest service

- `telemetry/parsing.py`: a pure function `parse(topic, payload, received_at) -> ParsedReading | Rejection`. It:
  - splits the topic;
  - rejects a wrong prefix or a wrong number of segments;
  - parses the JSON;
  - checks that `v == 1`;
  - applies the event-time rules.

  It has no Django or MQTT dependencies, so it is easy to test.
- `telemetry/management/commands/run_mqtt_ingest.py`. It:
  - uses `paho-mqtt` 2.x with protocol `MQTTv5`;
  - uses TLS with `ca_certs`, `certfile` and `keyfile`;
  - connects with `clean_start=False`, session expiry 3600, a fixed client ID and QoS 1;
  - reconnects with backoff.

  In `on_message` it:
  1. stamps `received_at`;
  2. parses the message;
  3. looks up the device by `device_id` in a small in-memory cache;
  4. if the device is unknown, creates a `Device` row without a scheme and stores no readings;
  5. otherwise inserts the `Reading` and updates `LatestValue` and `last_seen_at`;
  6. enqueues `telemetry.process_reading` for devices that are assigned to a scheme.

  It logs every rejection with its reason and keeps per-minute counters.
- Settings come from the environment: `MQTT_HOST`, `MQTT_PORT`, `MQTT_CLIENT_ID`, `MQTT_TOPIC`, `MQTT_CA_CERT`, `MQTT_CLIENT_CERT`, `MQTT_CLIENT_KEY`. The certificate files are mounted read-only into the container from outside the repo.
- Add a compose service `mqtt-ingest` (snippet in architecture-iot.md, plus a volume for the certificates). Add `paho-mqtt` to `requirement.txt`. The image is Python 3.8, which `paho-mqtt` 2.x supports.

**Done when:**
- unit tests cover a valid reading, `ts = 0`, a future `ts`, `val = null`, an unknown `v`, a malformed topic and invalid JSON;
- run against the broker, rows appear for an assigned device, with `event_at_source = received`;
- after the service is stopped for 5 minutes and started again, the queued messages arrive marked `delayed`.

**Progress (2026-12-29), on branch `feature/mqtt-phase2`: done against the simulator.**

- **Code:**
  - `telemetry/parsing.py` turns a message into a reading or a rejection, without Django or MQTT.
  - `telemetry/ingest.py` stores it.
  - `telemetry/service.py` handles the MQTT side.
  - `manage.py run_mqtt_ingest` runs it all.
  - `telemetry/tasks.py` has `telemetry.process_reading`, which does nothing until phase 3.
- **How it stores:**
  - An unknown device becomes an unassigned `Device`. Only devices assigned to a scheme get their readings stored.
  - Device lookups are cached for a minute, so an assignment in the admin takes effect within that time.
  - `last_seen_at` is written at most once a minute per device.
  - A late message doesn't overwrite a newer `LatestValue`, and a `null` value doesn't replace a real one.
- **Reliability:**
  - Messages are acknowledged only after they are stored (paho `manual_ack`).
  - If the database stays unreachable after 3 attempts, the service stops without acknowledging. Compose restarts it, and the broker delivers the message again.
  - A message that fails for any other reason is logged and dropped, so one bad message can't block the service by being redelivered after every restart.
  - Every minute the log shows how many messages arrived and what happened to them.
- **Compose:**
  - `mqtt-ingest` (profile `ingest`) reads from Practica's broker with `.env.mqtt`. Copy `backend/asset-management-tool/.env.mqtt.example` to make it.
  - `mqtt-ingest-sim` (profile `sim`) reads from the test broker and needs no env file.
  - `paho-mqtt==2.1.0` is in `requirement.txt`.
- **Tests:** 57 backend tests pass. The new ones cover:
  - every parsing case listed above, and more;
  - unknown, unassigned and inactive devices, duplicates, late and null values, and the once-a-minute `last_seen_at`;
  - the backlog window, acknowledging, and database outages.
- **Run against the simulator** (3 own and 5 foreign devices, a report every 20 s):
  - All 8 devices registered themselves as unassigned.
  - After two were assigned, their readings appeared within a minute, with `event_at_source = received` and `ts_raw = 0`. Nothing was stored for the others.
  - The service was stopped for 5 minutes and started again. It resumed its session and received 204 queued readings within 27 s, all marked `delayed`. Readings after that window were not marked.
- **Not yet tested against Practica's broker,** because it delivered no messages in Phase 0.

### Phase 3: alerts

- `telemetry/tasks.py`:
  - `process_reading` checks thresholds and opens or resolves an `Alert`. On open, it creates a `NotificationStore` row with `notf_type="tap_alert"` and calls the existing `sendPushNotification` on the scheme slug's topic.
  - `silence_check` opens a `silent` alert for devices without messages for more than N hours.
- Readings marked `delayed` never open an alert.
- Thresholds live in settings for now: battery below 3.5 V, solar 0 for 2 days, silent for more than 6 hours, moved more than 200 m. They will be tuned once the phase 0 sample is in.

**Done when:** a simulated low-battery reading opens one alert, creates one notification and sends one push; repeating it sends nothing; a good reading resolves it.

**Progress (2026-12-29), on branch `feature/mqtt-phase3`: done against the simulator.**

- **Code:**
  - `telemetry/alerts.py` holds the rules.
  - `process_reading` runs them for every stored reading.
  - `silence_check` runs every 15 minutes. Migration `telemetry/0003` seeds it in `django_celery_beat`, and beat already runs inside the worker (`worker -B`, see `run_ams.sh`).
  - Thresholds are in `TELEMETRY_ALERTS` in `settings.py`.
- **How alerts open and close:**
  - Opening an alert creates the `Alert` row, a `NotificationStore` row (`notf_type="tap_alert"`, English and Nepali text) and one push to the scheme's topic, in that order.
  - If two workers try to open the same alert at once, the partial unique index stops the second.
  - Resolving sends nothing.
- **The rules:**
  - **Low battery:** opens below 3.5 V and resolves at 3.6 V or more. The gap keeps a battery hovering around 3.5 V from opening and resolving over and over.
  - **Not charging:** opens when no `solar` reading above 0.5 V has arrived for 48 hours, and only if the device has been sending `solar` for at least that long. Otherwise every new tap would open it on its first night.
  - **Silent:** opens after no message for 6 hours. It is skipped entirely when no device at all, ours or foreign, was heard from in the last 30 minutes. That means our own outage, and it shouldn't page every scheme. Any message resolves it, including a delayed one.
  - **Moved:** opens when the tap is more than 200 m from its home position. Home is learned from the first position, and clearing it in the admin accepts a planned move. `lat` and `lon` arrive as separate messages, but a stale half can only make the distance smaller, so it can't cause a false alert.
  - **Delayed readings** never open or resolve an alert, except "silent".
  - **Out-of-order readings:** a reading older than the device's latest value for the same name is ignored.
  - **Late tasks:** a reading received before an alert opened doesn't resolve it.
- **Push switch:** `TELEMETRY_PUSH=false` in the environment turns pushes off. The push code uses the Firebase key in `pusher.py`, so switch it off in development.
- **Tests:** 93 backend tests pass. The alert tests feed messages through the real ingest code and then run the task.
- **Run against the simulator** (worker with `TELEMETRY_PUSH=false`, simulator with `battery_drain` and `moved` scenarios):
  - The worker first processed 12,329 queued readings from phase 2 without opening anything. Both taps learned their home position.
  - Tap 2 jumped 500 m and opened one *moved* alert ("494 m from where it was installed").
  - Tap 1's battery fell from 3.83 V and opened *low battery* at 3.48 V. The readings at 3.42 and 3.32 V sent nothing more.
  - After Tap 1 browned out, a silence check with a 1-minute threshold opened *silent* once, and a second check opened nothing.
  - A hand-published `bat = 3.72` resolved both alerts.
- **Still open:**
  - The Nepali texts need checking by a native speaker.
  - The thresholds need tuning on real data.
  - ~~The Android app doesn't know `tap_alert` yet (phase 6).~~ Done in phase 6: tap alerts get a tap icon and open the Taps tab.

### Phase 4: read API

Endpoints under `/api/v1/telemetry/`, using the existing JWT authentication. Every endpoint returns only the logged-in user's scheme, the same way `NotificationStoreList` does.

| Endpoint | Returns |
|---|---|
| `GET devices/` | The scheme's devices with label, status, `last_seen_at`, latest `bat`, `rssi`, `solar`, `lat`/`lon`, and today's litres |
| `GET devices/{device_id}/daily/?date_from&date_to` | `DailyUsage` rows |
| `GET devices/{device_id}/readings/?name&date_from&date_to` | Raw readings for the detail chart, paginated |
| `GET alerts/?open=true` | Open and recent alerts |

Status is worked out on the server (`ok`, `warning`, `silent`, `unassigned`), so the Android app, the React dashboard and later clients all show the same thing.

**Done when:** the endpoints are documented in Swagger, and tests prove that a user of scheme A cannot see scheme B's devices.

**Progress (2026-12-29), on branch `feature/mqtt-phase4`: done against the simulator.**

- **Code:**
  - `telemetry/api/` holds the views, serializers and URLs.
  - `telemetry/status.py` works out each device's status.
  - The endpoints appear in Swagger under the `telemetry` tag, with their query parameters.
- **What the endpoints return:**
  - `devices/`:
    - The scheme's active devices, with `name`, which is the label or "Tap" and the start of the ID.
    - `status`, `open_alerts`, `last_seen_at`, and the latest `bat`, `solar`, `rssi`, `lat` and `lon`.
    - `dispenses_today` and `litres_today`, which stay `null` until phase 5 fills `DailyUsage`.
    - A constant number of queries, however many devices the scheme has.
  - `daily/`: the last 30 days by default.
  - `readings/`:
    - The last 7 days by default, oldest first, optionally filtered by `name`.
    - Paginated: 1000 per page, or up to 5000 with `page_size`.
  - `alerts/`:
    - Open alerts plus those opened in the last 30 days, newest first.
    - `open=true` gives only open alerts, and `open=false` only resolved ones.
    - `device_id` filters to one tap.
- **Dates and days:**
  - Dates in query parameters are Gregorian `YYYY-MM-DD`, like the rest of the API since the Nepali calendar was removed.
  - Days are UTC days.
  - A bad date returns 400 with a clear message.
- **Status:**
  - `silent` if a *silent* alert is open, or if nothing was heard for 6 hours. The second part covers the minutes before the next silence check.
  - Otherwise `warning` if any other alert is open, and otherwise `ok`.
  - `unassigned` exists for later admin clients. The scheme endpoints never show it.
- **Scope:**
  - Users only see their own scheme. Another scheme's device gives 404, and a user without a scheme sees empty lists.
  - Unassigned and inactive devices aren't listed.
- **Tests:** 119 backend tests pass. The 26 API tests use real JWTs, as the Android app does.
- **Run against the dev database with the simulator's data,** over HTTP with a test caretaker (`sim-caretaker`, no password):
  - Both taps were listed, Tap 2 as `warning` because of its open *moved* alert.
  - The alerts from the phase 3 run were listed.
  - Tap 1 had 1,068 battery readings, paginated.
  - Another scheme's device gave 404, no token gave 401, and a bad date gave 400.
- **Not related to telemetry:** Swagger logs errors for several existing views (`WaterTariffUpdateView`, `UpdateCareTakerView` and others) while building the schema. The schema still builds.

### Phase 5: daily volume

- `telemetry.daily_rollup` runs hourly. Every run recalculates "today so far" and "yesterday" for each assigned device, using the UTC day of `event_at`. Recalculating yesterday lets late messages after a reconnect still land on the right day. The volume calculation:
  - `dispenses` is the counter's increase over the day: the last `tach` reading of the day minus the last one before the day started;
  - if the counter goes down, it has reset, and counting starts again from the new value; the day is marked `complete = False`;
  - `litres` = `dispenses × litres_per_token`.
- For schemes with `supply_from_telemetry = True`, the task adds up the devices' litres per day. It then creates or updates that scheme's `WaterSupplyRecord(supply_date, is_daily=True)` with `source="telemetry"`. `supply_date_np` is no longer filled.
- The create view for manual records refuses to overwrite a `source="telemetry"` record and returns a clear error message. `supply_record_notify` skips schemes with `supply_from_telemetry = True`.
- **Unblocked:** Practica confirmed that `tach` is a running (cumulative) counter. When it resets is still open (question 2); the rollup detects a reset whenever the counter goes down.

**Built** in `telemetry/rollup.py`, the task `telemetry.daily_rollup` (seeded hourly by migration `telemetry/0006`) and `telemetry/test_rollup.py`:
- **Stale duplicates:** a decrease to a value already seen that day is an older message delivered again (QoS 1, without device time), not a reset; it is skipped.
- **Complete** means: the day is over, there was a reading before it, no reset, and no silence longer than `TELEMETRY_ALERTS['SILENT_HOURS']` (6 h), measured from the last reading before the day.
- **After a reset** counting starts again from the first new value, so the dispenses between the reset and that reading are not counted. In the simulator (counter back to 0) that loses about one report interval: 2 of 125 dispenses on the reset day. If Practica confirms that the counter restarts at 0, count the first value too.
- **Supply records:** a day with no tap reports gets no record. A record entered by hand is never overwritten; manual entry (app and dashboard) refuses days measured by TokenTap, with a clear message.
- **End-to-end check:** 4 days of simulator backfill (3 taps, one counter reset, dispenses around midnight, 10% duplicates) fed through the parser and ingest code: every day without a reset matched the totals computed directly from the raw messages, and the scheme records equal the sum of the taps.

**Done when:** tests cover a normal day, a day across a counter reset, a day with a gap, and a late message after midnight (UTC). The scheme's existing supply report shows telemetry days without any change to the report code.

### Phase 6: Android app

The app follows the same structure as the `service` feature: Retrofit service, repository, Hilt module and fragment with its ViewModel.

- **New package `tap/`**:
  - `data/remote/TapService.kt` with the four endpoints above;
  - `data/TapRepository.kt` (with an `ITapRepository` interface);
  - `di/TapNetworkModule.kt`;
  - `ui/TapListFragment` and `ui/TapDetailFragment` with their ViewModels.
- **New bottom-navigation tab "Taps"**, in `res/menu/bottom_nav_menu.xml` and `main_navigation.xml`. The list shows a status chip per tap with text and an icon as well as colour, plus last seen, battery, signal and litres today. The detail screen shows a 30-day bar chart of litres, the latest values, and open alerts.
- **Offline**: a Room entity `TapStatus` holds the last device list, so the screen works without a connection, the way the cashbook does now. This raises `AppDatabase` to version 4 (the Nepali-calendar removal already took it to 3), with a migration.
- **Supply screen** (`SupplyServiceFragment`): `GET water-supply-record/{lang}/get/` gets a new `source` field, added to `GetWaterSupplyRecordSerializers` and to `WaterSupplyRecordResponse`. When it is `telemetry`, the field is pre-filled and read-only, with the label *measured by TokenTap*.
- **Notifications**: the API already returns `notf_type`, because `NotificationStoreSerializer` uses `fields = '__all__'`. Add it to `Notification.kt`, so the list can show a tap icon for `tap_alert`. Tapping a tap alert opens the Taps tab. Pushes need no change: `MessagingService` already shows every message on the scheme's topic.

**Built** (branch `feature/mqtt-phase6`):
- `tap/` package as above, plus a Room cache `TapStatus` (database version 4, with a real `Migration(3, 4)`; the Room schema is exported to `app/schemas/`).
- **Taps tab:** the list shows each tap's status as a chip with text and an icon (colours from the Okabe-Ito palette only, never red against green), last seen, battery, signal and litres today. The detail screen shows the latest values, open alerts, and a 30-day bar chart drawn on a Canvas (no chart library; JitPack is gone). Days that are not complete get a hatched bar and a legend line.
- **Supply screen:** `source` is returned by the server; a `telemetry` day is shown filled in and read-only with "Measured by TokenTap". Server errors in DRF's `{"error": [...]}` form are now shown as plain text (`apiErrorMessage` in `NetworkWrapper.kt`).
- **Notifications:** `notf_type` is read; tap alerts get a tap icon and open the Taps tab.
- **Tests:** 49 JVM unit tests pass (31 new: mappers, status chips, chart scaling, formatting, the migration SQL against Room's exported schema, error parsing). Built with `cimg/android:2021.10`.
- **Not yet verified on a device:** layouts and chart drawing, the migration on a real version 3 database, the Nepali UI, and navigation from a notification.

**Done when:** on a test scheme with one assigned device, a caretaker sees the tap, its latest values and today's litres; sees the supply value as measured; and receives a test alert.

### Phase 7: React dashboard (short)

The same endpoints feed a tap list with a map, using the scheme's `lat`/`lon`, and the daily volume per tap. The existing supply report already includes telemetry days after phase 5.

**Built** (branch `feature/mqtt-phase7`):
- **Taps page** in the configuration panel (`/auth/taps`, menu entry under Service), because the telemetry endpoints need a logged-in user of the scheme. Table with status chip (text and icon; Okabe-Ito colours only), last seen, battery, signal, litres today and open alerts.
- **Map:** Leaflet with OpenStreetMap tiles (decided 2026-12-31: OpenStreetMap is fine, although users' browsers load tiles from its servers). Markers in the status colours with the status icon; without tap positions the map centres on the scheme's latitude/longitude, and without either it is hidden.
- **Detail** (`?device=<id>`; since React upgrade step 3 `/auth/taps/<id>`, and the old address redirects there): latest values, open alerts and a 30-day echarts bar chart; incomplete days are lighter and hatched, with a legend and tooltip note.
- **Supply records:** the list endpoint returns `source` (read-only); telemetry days show "Measured by TokenTap" and offer delete but not edit. The server's `{"error": [...]}` message is shown as plain text.
- **Dependencies:** `leaflet` 1.9, `react-leaflet` 3.1.0 and `@react-leaflet/core` 1.0.2 (later versions don't build with CRA 4's webpack 4), `@types/leaflet` 1.9.13 (later ones need a newer TypeScript). *(Update 2027-01-01: those pins are gone. The React upgrade moved to Vite, react-leaflet 5 (which brings its own core) and `@types/leaflet` 1.9.23; see [plan-react-upgrade.md](plan-react-upgrade.md).)*
- **Checks:** type check clean, ESLint no new warnings, 23 new unit tests pass (the one failing test, `App.test.tsx`, failed before), build succeeds. Not yet tried in a browser. *(Update 2027-01-01: the React upgrade's browser smoke run opens `/auth/taps` and a tap's detail in English and Nepali, with one demo tap that has a battery value, no position and no alerts. The map with markers, the alert list and the 30-day chart with data still haven't been seen in a browser.)*

### Phase 8: operations

- Ingest health is checked in two ways. A heartbeat log line every minute reports the counts of messages received, stored and rejected. An alert fires if no message has arrived from any device for 1 hour.
- A retention task removes raw `Reading` rows older than 13 months.
- A runbook in `docs/` covers rotating the client certificate, adding a device and what to do after a long outage. An outage longer than the 1-hour session expiry loses data, because the broker drops what it queued.

**Built** (branch `feature/mqtt-phase8`):
- **Heartbeat:** the existing line now starts with the three totals, e.g. `heartbeat last 60 s: received 12, stored 10, rejected 1 (duplicate 1, rejected:bad_json 1)`.
  - A failed connection (TLS, DNS or network) was invisible before: paho only logs it at debug level. It is now logged as a warning, and the heartbeat ends in `NOT CONNECTED to the broker`. Checked against the test broker with a wrong CA certificate.
- **Ingest-down alert** (`telemetry/ops.py`, task `telemetry.ingest_health`, every 5 minutes):
  - No message from any device for 60 minutes opens an `IngestOutage` and mails the operators once; messages arriving again resolve it and mail once more, saying how long the gap was and whether data was lost.
  - Mail goes to `TELEMETRY_OPS_EMAILS` (new setting; SMTP through Django's `EMAIL_*` settings from the environment). Without addresses, or when sending fails, the message is only logged as an error. Django's `ADMINS` is not used, because setting it would also mail every server error.
- **Health endpoint** `GET /api/v1/telemetry/health/`, without login, for an uptime monitor: 200 `{"status": "ok" | "no_data", ...}`, 503 `{"status": "down", ...}`. It also reports `"scheduler": "stale"` when the health task hasn't run for 15 minutes, because a stopped Celery beat can't mail about itself.
- **Celery beat as a compose service** (`celery-beat`, `restart: always`). Before, beat only ran as a detached `worker -B` started by `run_ams.sh`, and nothing restarted it. Both copies of `run_ams.sh` now start the service instead, so there is never a second beat.
- **Client certificate:** the ingest service logs its expiry at start and mails the operators daily once it expires within 30 days. `cryptography` (already installed through firebase-admin) is now a direct dependency.
- **Retention** (task `telemetry.retention`, daily at 02:30 UTC): deletes readings received more than 13 calendar months ago, in batches of 10,000, using a new BRIN index on `received_at`. Daily totals, latest values and alerts stay.
- **`manage.py telemetry_rollup --days N`** recalculates past days after Celery or beat was down for longer than the two days the hourly rollup covers.
- **Runbook:** [runbook-tokentap.md](runbook-tokentap.md).
- **Tests:** 23 new in `telemetry/test_ops.py`. The API contract was re-recorded: only the six calls to the health endpoint were added, and no existing call changed.
  - The contract check only replays recorded calls, so it doesn't notice new routes on its own. Re-record after adding one.

## Test broker and simulator

[`mqtt-sim/`](../mqtt-sim/README.md) has a local stand-in for Practica's broker. Start it with `docker compose --profile sim up`, after running `mqtt-sim/make-certs.sh` once. It consists of:

- **A Mosquitto broker** with MQTT 5, TLS, client certificates from a test CA, and an ACL. The ACL lets us subscribe but not publish, as at Practica.
- **A simulator** whose trackers publish credible values: battery and solar follow the sun in Kathmandu, `tach` follows morning and evening demand, and IDs are UUIDv7.

It supports every phase from 2 onwards:

- **Phase 2:** the `mqtt-ingest-sim` service runs the ingest command against it. Scenarios produce the cases the parser must reject (unknown `v`, malformed topic, invalid JSON, `val = null`) and QoS 1 duplicates. Foreign devices test the filter on our registry.
- **Phase 3:** scenarios for low battery, solar fault, silence and a moved device drive the alerts.
- **Phase 5:** backfill mode writes days of history with `ts` filled in, as JSON Lines, so the rollup tests need no broker. Scenarios add counter resets and dispenses around local midnight.
- **Reconnect handling:** stop the subscriber and start it again to get the broker's queued burst.

The simulator's units, names and frequencies are our working assumptions. Tune them to the Phase 0 recording once it exists.

## Decisions

| Decision | Recommendation |
|---|---|
| Should telemetry write to `Income`? | **No, not for now.** Tokens are paid for when they're sold, not when they're used, so dispenses aren't income. Later we can show expected revenue (dispenses × token price) next to the cashbook to check it against sales. |
| Should telemetry replace the caretaker's supply entry? | **Only per scheme, by opt-in** (`supply_from_telemetry`). A scheme can have piped connections as well as taps, so for those schemes the tap volume would be too low. |
| Can we live with `ts = 0`? | **Yes, for status and daily volume**, using the rules above. Ask Practica to fill `ts` anyway. It makes deduplication exact and puts late messages on the right day. |
| Is `tach` a cumulative counter or a count per interval? | **Cumulative: a running counter** (confirmed by Practica). Duplicates from QoS 1 therefore add nothing, and phase 5 can go ahead without `ts` or a message ID. |

## Questions for Practica

The connection and session questions are answered. Still open:

1. Can the devices fill `ts`? Until then, is there a broker-side timestamp or message ID we can use?
2. ~~What does `tach` mean?~~ A running counter (answered). Still open: does it reset (power loss, battery swap, rollover), and when?
3. Units of `bat`, `solar` and `rssi`, and which names and values occur under `st`.
4. How often each device sends each value.
5. How we learn which `device-id` belongs to which tap and scheme, and how device swaps are communicated.
6. Is the 1-hour session expiry fixed, or can it be longer, to survive longer outages? How many messages does the broker queue per offline session? We set the local test broker to match.
7. Is ~20 L per token fixed, or does it differ per tap?
8. Which broker software do you run? We can then run the same one locally.
9. Are devices publishing to `t/post1/prac1/#` right now, and how many? Over 22 hours of connected time in December 2026 we received nothing, although the subscription was granted. Does our certificate have read access to these topics, and is it tied to a particular client ID?
