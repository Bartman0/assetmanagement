# Architecture: TokenTap telemetry over MQTT

**Status (2027-01-01): built, not deployed.** All phases of [plan-mqtt-ingestion.md](plan-mqtt-ingestion.md) are built on the feature branches (`feature/mqtt-phase8` and the branches built on it), but none of it is on `master` or in production yet. It hasn't received data from Practica's broker: in December 2026 the broker delivered no messages to our subscription (the plan's question 9). Where this page and the plan differ, the plan is newer. This page extends the current architecture in [architecture.md](architecture.md) to receive and process telemetry from Practica's **TokenTap** water points over MQTT. The work is split into phases in [plan-mqtt-ingestion.md](plan-mqtt-ingestion.md).

In the diagram, new parts have an **orange dashed border and a ★ label**, and new data flows are **thick orange arrows**. Grey boxes and thin grey arrows already exist; blue boxes are external services. Colours come from the colour-blind-safe Okabe-Ito palette, and the ★ labels, dashed borders and arrow thickness carry the same information without colour.

## What TokenTap provides

From Practica's public pages ([drinking water supply](https://www.practica.org/drinking-water-supply/), [TokenTap](https://www.practica.org/our-innovations/tokentap/)) and the topic documentation and access Practica provided in December 2026:

- **TokenTap is mechanical.** A user inserts a plastic token and the tap dispenses a fixed volume of about 20 litres.
- **A Tap&Track tracker on each tap reports telemetry.** It has a SIM card and a battery, and its messages are published on Practica's MQTT broker, which we subscribe to.
- **Each message is one measurement or status value** for one device: for example battery, position, signal strength, solar or `tach`.

## Message contract

### Connection

| Item | Value |
|---|---|
| Protocol | MQTT 5 over TLS (`mqtts`) |
| Authentication | Client certificate and private key issued by Practica |
| Server certificate | Signed by Practica's own CA (trust anchor), not a public CA |
| Host and port | Known. They are kept in an untracked env file and not written here, because this repo is public. |
| Session | Persistent: clean start off, session expiry 3600 s. While we are disconnected, the broker queues our messages for at most one hour. |
| QoS | 1. A message can be delivered more than once. |

### Subscription

```
t/post1/prac1/#
```

This delivers every message from every Practica device, not only the devices on our schemes. We filter on our own device registry (see `Device` below).

### Topic structure

```
t/post1/prac1/d/{device-id}/{type}/{name}
```

| Segment | Meaning |
|---|---|
| `{device-id}` | Unique device ID (UUID), e.g. `019c5bb4-3b64-73af-a994-383beb90a99c` |
| `{type}` | `tel` = measurement, `st` = status |
| `{name}` | What is measured, e.g. `bat`, `lat`, `lon`, `tach`, `solar`, `rssi` |

Example: `t/post1/prac1/d/019c5bb4-3b64-73af-a994-383beb90a99c/tel/bat`

### Body (JSON)

```json
{"v": 1, "ts": 0, "sid": "019c5bbe-ed51-7cf4-ae01-6ba219920829", "val": 3.91}
```

| Field | Meaning |
|---|---|
| `v` | Version of the message format |
| `ts` | Meant as the time of the measurement, in Unix seconds, UTC. **In practice it is always `0`** (see below). |
| `sid` | Sensor ID |
| `val` | Measured value; `null` when there is no valid value |

### Event time

Neither the broker nor MQTT 5 puts a timestamp on messages. While `ts` is `0`, the only time we have is when our ingest service received the message.

| Situation | `event_at` | `event_at_source` |
|---|---|---|
| `ts` on or after 2024-01-01 and at most 5 minutes ahead of the receive time | `ts` | `device` |
| `ts` is `0`, missing, earlier than 2024-01-01 or more than 5 minutes in the future | the receive time | `received` |

- The original `ts` is always kept, so readings start using device time automatically once Practica fills `ts`.
- After a reconnect, the broker delivers up to an hour of queued messages in one burst. Messages that arrive in the first 30 s after a resumed session are marked `delayed`: they count towards daily volume but never trigger alerts.
- Days are UTC days, like every date in the application (docs/plan-remove-nepali-calendar.md).

### How we interpret the names

Units and exact meanings still need to be confirmed with Practica (see the questions at the end). Until then this is the working assumption:

| Name | Working assumption | Used for |
|---|---|---|
| `bat` | Battery voltage (the example shows 3.91) | Low-battery alert |
| `solar` | Solar panel voltage or charge | Charging-problem alert |
| `rssi` | Cellular signal strength (dBm) | Weak-signal indication per tap |
| `lat`, `lon` | GPS position | Tap location on a map; detecting a moved device |
| `tach` | Cumulative dispense counter | Daily volume (see *Daily volume*) |

```mermaid
flowchart TB
    %% ---------- Field ----------
    subgraph site["Water point (per scheme)"]
        direction LR
        tokentap["TokenTap<br/>mechanical · token → ~20 L"]
        tracker["Tap&Track tracker<br/>bat · solar · lat/lon · rssi · tach<br/>SIM card"]
    end

    broker{{"MQTT broker (Practica)<br/>MQTT 5 · TLS · client certificate<br/>t/post1/prac1/d/{device}/{type}/{name}"}}

    %% ---------- People & clients ----------
    caretaker(["Caretaker"])
    webuser(["Scheme admin / manager"])
    android["Android app<br/>+ Taps tab · measured supply · alerts"]
    spa["React dashboard<br/>+ tap map · volume · device health"]

    %% ---------- Backend ----------
    subgraph compose["docker-compose"]
        direction TB
        ingest["★ mqtt-ingest service<br/>manage.py run_mqtt_ingest · paho-mqtt<br/>subscribe t/post1/prac1/# · QoS 1<br/>event time = ts, else receive time<br/>parse → store → enqueue"]
        subgraph web["web — Django + DRF"]
            direction LR
            api["/api/v1/ (existing)"]
            telapi["★ /api/v1/telemetry/<br/>devices · daily usage · readings · alerts"]
        end
        redis[("redis")]
        beat["celery beat<br/>+ ★ daily rollup · silence check"]
        worker["celery worker<br/>existing reminder tasks"]
        tel["★ telemetry tasks<br/>device-health alerts<br/>daily volume rollup"]
        db[("Postgres<br/>existing tables + ★ telemetry tables")]
    end

    fcm{{"Firebase Cloud Messaging"}}

    %% ---------- Flows ----------
    tokentap --- tracker
    tracker -->|"cellular (SIM)"| broker

    broker ==>|"★ MQTT 5 over TLS"| ingest
    ingest ==>|"★ readings · latest values"| db
    ingest ==>|"★ enqueue"| redis
    beat ==>|"★ enqueue rollup / checks"| redis
    redis ==> tel
    tel ==>|"daily volume → DailyUsage, WaterSupplyRecord<br/>alerts → NotificationStore"| db
    tel ==>|"★ alert push"| fcm
    telapi ==> db

    caretaker --> android
    webuser --> spa
    android -->|"REST · JWT"| api
    spa -->|"REST · JWT"| api
    spa ==>|"★ REST · JWT"| telapi
    android ==>|"★ REST · JWT"| telapi
    api --> db
    redis --> worker
    worker --> db
    worker --> fcm
    fcm -.->|"push"| android

    %% ---------- Styling (colour-blind safe: Okabe-Ito orange / blue + neutral grey) ----------
    classDef new fill:#FFE3C2,stroke:#D55E00,stroke-width:3px,stroke-dasharray:8 4,color:#000
    classDef existing fill:#F7F7F7,stroke:#6E6E6E,stroke-width:1px,color:#222
    classDef external fill:#D6E9F8,stroke:#0072B2,stroke-width:2px,color:#00304F
    class ingest,telapi,tel new
    class android,spa,api,redis,beat,worker,db existing
    class tokentap,tracker,broker,fcm external
    style site fill:#FFFFFF,stroke:#0072B2,stroke-width:2px
    style compose fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
    style web fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
    linkStyle 2,3,4,5,6,7,8,9,14,15 stroke:#D55E00,stroke-width:3px
```

We don't build the blue boxes; we integrate with them.

## Where to implement it

| Part | Where |
|---|---|
| **`telemetry` Django app** | `backend/asset-management-tool/telemetry/`, next to `users`, `config_pannel`, `finance` and `maintenance`. Models:<br>• `Device`: `device_id` (UUID from the topic), FK to `WaterScheme` (nullable until assigned), label, litres per token, `first_seen_at`, `last_seen_at`;<br>• `Reading`: device, `sid`, `kind`, `name`, `value` (nullable), `format_version`, `ts_raw`, `received_at`, `event_at`, `event_at_source`, `delayed`;<br>• `LatestValue`: the latest value per device and name;<br>• `DailyUsage`: dispenses and litres per device per UTC day;<br>• `Alert`: open and resolved alerts per device, so a condition pushes only once.<br>Field-level detail is in the plan. |
| **Changes to existing models** | `WaterScheme` gets `supply_from_telemetry` (a `timezone` field was added too, and dropped again when days became UTC days). `WaterSupplyRecord` gets `source` (`manual` or `telemetry`) and a unique constraint on `(water_scheme, supply_date)`. |
| **Ingest service** | `telemetry/management/commands/run_mqtt_ingest.py`, run as its own compose service on the backend image (snippet below). It keeps one long-lived connection to the broker, which doesn't fit in `web` (each WSGI worker would subscribe again) or in Celery (short tasks). It stays thin:<br>1. record the receive time first;<br>2. split the topic into `device-id`, `type` and `name`, parse the JSON body, and work out the event time (see *Event time*);<br>3. drop and log messages with an unknown `v`, a malformed topic, or unparseable JSON;<br>4. for unknown device IDs, create a `Device` without a scheme so an admin can assign it, and store no readings;<br>5. for known devices, insert the `Reading`, update `LatestValue` and `last_seen_at`;<br>6. enqueue a processing task for devices assigned to a scheme. |
| **Connection settings** | `paho-mqtt` 2.x with MQTT 5, TLS with Practica's CA and our client certificate, QoS 1, a fixed client ID with clean start off and session expiry 3600 s. Reconnect with backoff. Run **exactly one** instance: a second one would receive every message twice. Host, port and certificate paths come from an untracked env file; the certificates are mounted from outside the repo (see *Known issues* in architecture.md). |
| **Duplicates** | Readings with a device time are deduplicated by a partial unique index on `(device, sid, name, ts_raw)`. Readings with a receive time have no reliable key, so the daily volume uses the counter's increase, which a repeated value doesn't change. |
| **Telemetry tasks** | `telemetry/tasks.py`, run by the existing Celery worker, which finds them through `autodiscover_tasks()`. Per reading: compare against alert thresholds. On a schedule (beat): an hourly daily rollup and a silence check every 15 minutes. Seed both `PeriodicTask` rows in a data migration, so they exist from install. |
| **Daily volume** | Per device and UTC day: dispenses = the increase of the `tach` counter, with resets detected when the counter goes down; litres = dispenses × litres per token. The rollup recalculates today and yesterday every hour, so messages that arrive late still land on the right day. For schemes with `supply_from_telemetry` switched on, the scheme's total is written to `WaterSupplyRecord` with `is_daily=True` and `source="telemetry"`. Caretakers can't overwrite those records, and `supply_record_notify` skips those schemes. `Income` is not touched: tokens are paid for when sold, not when used. |
| **Alerts** | Low battery, solar not charging, device silent, and device moved (position changed beyond a threshold). Opening an alert creates a `NotificationStore` row and calls `sendPushNotification` with `notf_type="tap_alert"`, the same way the existing reminders work. Readings marked `delayed` don't open alerts. |
| **Read API and screens** | `/api/v1/telemetry/` for devices with status and latest values, daily usage, readings and alerts, limited to the user's scheme. Status is worked out on the server. React gets a tap map and health view (`actionNames` + `store/modules`). Android gets a Taps tab (Repository + Retrofit service + Room cache), a read-only *measured by TokenTap* supply value, and a tap icon for `tap_alert` notifications. |
| **Data volume** | A device sending six values every 15 minutes produces about 210,000 rows a year. That is fine for a plain Postgres table with an index on `(device, name, event_at)`. A retention task removes raw readings older than 13 months; `DailyUsage` keeps the history. |

### Compose service

```yaml
  mqtt-ingest:
    <<: *mqtt-ingest                                  # build, command, depends_on: db and redis
    profiles: ["ingest"]
    env_file:
      - ./backend/asset-management-tool/.env.dev
      - ./backend/asset-management-tool/.env.mqtt   # untracked: broker settings
    volumes:
      - ${MQTT_CERT_DIR:-./mqtt}:/run/secrets/mqtt:ro  # untracked: CA, client certificate and key
    restart: always
```

Start it with `docker compose --profile ingest up -d mqtt-ingest`. `.env.mqtt` holds `MQTT_HOST`, `MQTT_PORT`, `MQTT_CLIENT_ID`, `MQTT_TOPIC=t/post1/prac1/#`, and the paths `MQTT_CA_CERT`, `MQTT_CLIENT_CERT` and `MQTT_CLIENT_KEY` under `/run/secrets/mqtt/`. Copy [`.env.mqtt.example`](../backend/asset-management-tool/.env.mqtt.example) to make it. The certificate files and `.env.mqtt` are gitignored.

A second service, `mqtt-ingest-sim` (profile `sim`), runs the same command against the local test broker.

For local development and tests, [`mqtt-sim/`](../mqtt-sim/README.md) provides a Mosquitto broker set up like Practica's and a simulator that publishes credible TokenTap telemetry, including fault scenarios.

## Questions for Practica

1. **Timestamps.** Can the devices fill `ts`? Until then, does the broker offer a timestamp or message ID we can use?
2. **Meaning of `tach`.** Answered: a running (cumulative) dispense counter. Still open: does it reset (power loss, battery swap, rollover), and when?
3. **Units.** Units for `bat`, `solar` and `rssi`?
4. **Status messages.** Which names appear under `st`, and what values can they have?
5. **Reporting frequency.** How often does each device send each value?
6. **`sid` versus `device-id`.** Can one device have several sensors for the same name?
7. **Mapping devices to water points.** How do we learn which `device-id` belongs to which tap and scheme, and how are device swaps communicated?
8. **Session expiry.** Is one hour fixed, or can it be longer, so a longer outage doesn't lose data? How many messages does the broker queue per offline session?
9. **Volume per token.** Is ~20 L fixed, or set per tap?
10. **Broker software.** Which broker do you run? Then our local test broker can be the same one.
11. **Live traffic and read access.** Are devices publishing right now, and how many? A 22-hour recording received nothing, although the subscription was granted. Does our certificate have read access to these topics, and is it tied to a particular client ID?
