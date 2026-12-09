# Target architecture: TokenTap telemetry over MQTT (proposal)

**Status: proposal, not implemented.** This page extends the current architecture in [architecture.md](architecture.md) to receive and process telemetry from Practica's **TokenTap** water points over MQTT. In the diagram, new parts have an **orange dashed border and a ★ label**, and new data flows are **thick orange arrows**. Grey boxes and thin grey arrows already exist; blue boxes are external services. Colours come from the colour-blind-safe Okabe-Ito palette, and the ★ labels, dashed borders and arrow thickness carry the same information without colour.

## What TokenTap provides

From Practica's public pages ([drinking water supply](https://www.practica.org/drinking-water-supply/), [TokenTap](https://www.practica.org/our-innovations/tokentap/)) and the topic documentation Practica shared in December 2026:

- **TokenTap is mechanical.** A user inserts a plastic token and the tap dispenses a fixed volume of about 20 litres.
- **A Tap&Track tracker on each tap reports telemetry.** It has a SIM card and a battery, and its messages are published on an MQTT broker that we can subscribe to over TLS. Connection details will follow.
- **Each message is one measurement or status value** for one device: for example battery, position, signal strength, solar or `tach`.

## Message contract

### Connection

MQTT over TLS. Host, port and authentication method haven't been communicated yet.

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
{"v": 1, "ts": 1769595330, "sid": "019c5bbe-ed51-7cf4-ae01-6ba219920829", "val": 3.91}
```

| Field | Meaning |
|---|---|
| `v` | Version of the message format |
| `ts` | Time of the measurement, Unix seconds, UTC |
| `sid` | Sensor ID |
| `val` | Measured value; `null` when there is no valid value |

### How we interpret the names

Units and exact meanings still need to be confirmed with Practica (see the questions at the end). Until then this is the working assumption:

| Name | Working assumption | Used for |
|---|---|---|
| `bat` | Battery voltage (the example shows 3.91) | Low-battery alert |
| `solar` | Solar panel voltage or charge | Charging-problem alert |
| `rssi` | Cellular signal strength (dBm) | Weak-signal indication per tap |
| `lat`, `lon` | GPS position | Tap location on a map; detecting a moved device |
| `tach` | Dispense counter | Daily volume and revenue (see *Rollups*) |

```mermaid
flowchart TB
    %% ---------- Field ----------
    subgraph site["Water point (per scheme)"]
        direction LR
        tokentap["TokenTap<br/>mechanical · token → ~20 L"]
        tracker["Tap&Track tracker<br/>bat · solar · lat/lon · rssi · tach<br/>SIM card"]
    end

    broker{{"MQTT broker (Practica)<br/>TLS · endpoint to follow<br/>t/post1/prac1/d/{device}/{type}/{name}"}}

    %% ---------- People & clients ----------
    caretaker(["Caretaker"])
    webuser(["Scheme admin / manager"])
    android["Android app<br/>+ tap status · alerts"]
    spa["React dashboard<br/>+ tap map · volume · device health"]

    %% ---------- Backend ----------
    subgraph compose["docker-compose"]
        direction TB
        ingest["★ mqtt-ingest service<br/>manage.py run_mqtt_ingest · paho-mqtt<br/>subscribe t/post1/prac1/# · QoS 1<br/>parse topic + JSON → store → enqueue"]
        subgraph web["web — Django + DRF"]
            direction LR
            api["/api/v1/ (existing)"]
            telapi["★ /api/v1/telemetry/<br/>devices · readings · alerts"]
        end
        redis[("redis")]
        beat["celery beat<br/>+ ★ daily rollup · silence check"]
        worker["celery worker<br/>existing reminder tasks"]
        tel["★ telemetry tasks<br/>device-health alerts<br/>daily volume & revenue rollups"]
        db[("Postgres<br/>existing tables + ★ Device · Reading")]
    end

    fcm{{"Firebase Cloud Messaging"}}

    %% ---------- Flows ----------
    tokentap --- tracker
    tracker -->|"cellular (SIM)"| broker

    broker ==>|"★ MQTT over TLS"| ingest
    ingest ==>|"★ raw readings · idempotent insert"| db
    ingest ==>|"★ enqueue"| redis
    beat ==>|"★ enqueue rollup / checks"| redis
    redis ==> tel
    tel ==>|"daily volume → WaterSupplyRecord<br/>daily revenue → Income<br/>alerts → NotificationStore"| db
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
| **`telemetry` Django app** | `backend/asset-management-tool/telemetry/`, next to `users`, `config_pannel`, `finance` and `maintenance`. Models:<br>• `Device`: `device_id` (UUID from the topic), FK to `WaterScheme` (nullable until assigned), litres per token, token price, `last_seen`, and the latest value per name;<br>• `Reading`: device, `sid`, `type`, `name`, `ts`, `val` (nullable), `v`, `received_at`, with a unique constraint on `(device, sid, name, ts)`. |
| **Ingest service** | `telemetry/management/commands/run_mqtt_ingest.py`, run as its own compose service on the backend image (snippet below). It keeps one long-lived connection to the broker, which doesn't fit in `web` (each WSGI worker would subscribe again) or in Celery (short tasks). It stays thin:<br>1. split the topic into `device-id`, `type` and `name`, and parse the JSON body;<br>2. drop and log messages with an unknown `v`, a malformed topic, or unparseable JSON;<br>3. insert the `Reading` with `ON CONFLICT DO NOTHING`, so redelivered QoS 1 messages are harmless;<br>4. update `Device.last_seen`. Unknown device IDs are stored once in `Device` without a scheme, so an admin can assign them;<br>5. enqueue a processing task for devices assigned to a scheme. |
| **Connection settings** | TLS on, QoS 1, a fixed client ID with a persistent session (`clean_session=False`), so the broker queues messages while the service restarts, if it supports that. Reconnect with backoff. Run **exactly one** instance: a second one would receive every message twice. Credentials and the CA certificate come from environment variables in an untracked env file, never from the repo (see *Known issues* in architecture.md). |
| **Telemetry tasks** | `telemetry/tasks.py`, run by the existing Celery worker, which finds them through `autodiscover_tasks()`. Per reading: compare against alert thresholds. On a schedule (beat): the daily rollup and a silence check that flags devices without messages for more than N hours. Seed both `PeriodicTask` rows in a data migration, so they exist from install. |
| **Rollups** | If `tach` turns out to be the dispense counter:<br>• **volume** = dispenses × litres per token, written to `WaterSupplyRecord` with `is_daily=True`;<br>• **revenue** = dispenses × token price, written to `Income`, which already has a `water_supplied` field.<br>Day boundaries follow the scheme's local day, not UTC, and the Nepali date fields (`supply_date_np`, `date_np`) are filled with `nepali_datetime`, like the existing code does. This replaces data the caretakers now enter by hand, so `supply_record_notify` and `income_notify` can be turned off for connected taps. |
| **Alerts** | Low battery, solar not charging, device silent, and device moved (position changed beyond a threshold). Each creates a `NotificationStore` row and calls `sendPushNotification` with `notf_type="tap_alert"`, the same way the existing reminders work. |
| **Read API and screens** | `/api/v1/telemetry/` for devices, latest values, readings and alerts, scoped by `{water_scheme_slug}` like the rest of the API. React gets a tap map and health view (`actionNames` + `store/modules`); Android gets a tap status screen (Repository + Retrofit service). |
| **Data volume** | A device sending six values every 15 minutes produces about 210,000 rows a year. That is fine for a plain Postgres table with an index on `(device, name, ts)`; add a retention job for raw readings once the daily rollups are in place. |

### Compose service

```yaml
  mqtt-ingest:
    build:
      context: ./backend/asset-management-tool/
    command: python manage.py run_mqtt_ingest
    env_file:
      - ./backend/asset-management-tool/.env.dev
      - ./backend/asset-management-tool/.env.mqtt   # untracked: broker credentials
    depends_on:
      - db
      - redis
    restart: always
```

`.env.mqtt` holds `MQTT_HOST`, `MQTT_PORT` (8883), `MQTT_USERNAME`/`MQTT_PASSWORD` or a client certificate, `MQTT_CA_CERT`, `MQTT_CLIENT_ID` and `MQTT_TOPIC=t/post1/prac1/#`. Add `paho-mqtt` to `requirement.txt`.

## Questions for Practica before building

1. **Connection.** Host, port, and authentication: username/password or client certificates? Which CA signs the server certificate?
2. **Session behaviour.** MQTT 3.1.1 or 5? Does the broker keep a persistent session for our client ID, and for how long? Does it retain messages? With MQTT 5 shared subscriptions we could run two ingest instances safely.
3. **Meaning and units per name.** Is `tach` a cumulative dispense counter, a count per interval, or something else, and does it reset (power loss, battery swap)? Units for `bat`, `solar` and `rssi`?
4. **Status messages.** Which names appear under `st`, and what values can they have?
5. **Reporting frequency.** How often does each device send each value?
6. **`sid` versus `device-id`.** Can one device have several sensors for the same name?
7. **Mapping devices to water points.** How do we learn which `device-id` belongs to which tap and scheme, and how are device swaps communicated?
8. **Backfill.** After an outage, do devices or the broker resend missed readings, and can `ts` arrive out of order?
9. **Volume per token.** Is ~20 L fixed, or set per tap?
