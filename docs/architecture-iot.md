# Target architecture: TokenTap telemetry (proposal)

**Status: proposal, not implemented.** This page extends the current architecture in [architecture.md](architecture.md) to take in data from Practica's **TokenTap** water dispensers. In the diagram, new parts have an **orange dashed border and a ★ label**, and new data flows are **thick orange arrows**. Grey boxes and thin grey arrows already exist; blue boxes are external services (Practica, Firebase). Colours come from the colour-blind-safe Okabe-Ito palette, and the ★ labels, dashed borders and arrow thickness carry the same information without colour.

## What TokenTap provides

Checked against Practica's public pages on 2026-10-18 ([drinking water supply](https://www.practica.org/drinking-water-supply/), [TokenTap](https://www.practica.org/our-innovations/tokentap/)):

- **TokenTap is mechanical.** A user inserts a plastic token and the tap dispenses a fixed volume of about 20 litres.
- **Tap&Track adds a small tracker** that "registers when the tap is opened". From that, Practica derives the volume dispensed and the revenue collected.
- **The tracker reports over a SIM card to Practica's cloud.** A battery lasts up to two years. Data appears on an online dashboard, and Practica says it "will be compatible with mWater".
- **The dashboard shows** consumption per site, breakdowns and interruptions, and daily and monthly revenue. It also helps with maintenance planning.

The data we work with is **dispense counts per tap**. Volume and revenue follow from them: count × litres per token, and count × token price. The trackers report to Practica's cloud, so we integrate with that cloud rather than with the devices.

```mermaid
flowchart TB
    %% ---------- Field ----------
    subgraph site["Water point (per scheme)"]
        direction LR
        tokentap["TokenTap<br/>mechanical · token → ~20 L"]
        tracker["Tap&Track tracker<br/>registers each dispense<br/>battery ~2 yrs · SIM card"]
    end

    practica{{"Practica cloud<br/>Tap&Track dashboard · mWater"}}

    %% ---------- People & clients ----------
    caretaker(["Caretaker"])
    webuser(["Scheme admin / manager"])
    android["Android app<br/>+ dispense counts · tap alerts"]
    spa["React dashboard<br/>+ per-tap volume & revenue"]

    %% ---------- Backend ----------
    subgraph compose["docker-compose"]
        direction TB
        subgraph web["web — Django + DRF"]
            direction LR
            api["/api/v1/ (existing)"]
            hook["★ /api/v1/telemetry/<br/>webhook in · readings out"]
        end
        redis[("redis")]
        beat["celery beat<br/>+ ★ hourly sync schedule"]
        worker["celery worker<br/>existing reminder tasks"]
        tel["★ telemetry tasks<br/>pull or receive dispense counts<br/>→ volume & revenue rollups<br/>→ tap-silent / battery alerts"]
        db[("Postgres<br/>existing tables + ★ Tap · DispenseCount")]
    end

    fcm{{"Firebase Cloud Messaging"}}

    %% ---------- Flows ----------
    tokentap --- tracker
    tracker -->|"cellular (SIM)"| practica

    practica ==>|"★ option A: webhook push"| hook
    beat ==>|"★ enqueue sync"| redis
    hook ==>|"★ enqueue"| redis
    redis ==> tel
    tel ==>|"★ option B: poll export / API"| practica
    tel ==>|"daily volume → WaterSupplyRecord<br/>daily revenue → Income (water_supplied)<br/>alerts → NotificationStore"| db
    tel ==>|"★ alert push"| fcm

    caretaker --> android
    webuser --> spa
    android -->|"REST · JWT"| api
    spa -->|"REST · JWT"| api
    spa ==>|"★ REST · JWT"| hook
    android ==>|"★ REST · JWT"| hook
    api --> db
    redis --> worker
    worker --> db
    worker --> fcm
    fcm -.->|"push"| android

    %% ---------- Styling (colour-blind safe: Okabe-Ito orange / blue + neutral grey) ----------
    classDef new fill:#FFE3C2,stroke:#D55E00,stroke-width:3px,stroke-dasharray:8 4,color:#000
    classDef existing fill:#F7F7F7,stroke:#6E6E6E,stroke-width:1px,color:#222
    classDef external fill:#D6E9F8,stroke:#0072B2,stroke-width:2px,color:#00304F
    class hook,tel new
    class android,spa,api,redis,beat,worker,db existing
    class tokentap,tracker,practica,fcm external
    style site fill:#FFFFFF,stroke:#0072B2,stroke-width:2px
    style compose fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
    style web fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
    linkStyle 2,3,4,5,6,7,8,13,14 stroke:#D55E00,stroke-width:3px
```

We don't build the blue boxes; we integrate with them.

## Where to implement it

| Part | Where |
|---|---|
| **`telemetry` Django app** | `backend/asset-management-tool/telemetry/`. Models: `Tap` (FK to `WaterScheme`, with Practica's tap/site ID, litres per token and token price) and `DispenseCount` (tap, period start, count). |
| **Sync task (option B)** | `telemetry/tasks.py`. A `PeriodicTask` row runs it every hour; seed that row in a data migration, so the schedule exists from install (see *Known issues* in architecture.md). The task fetches new counts from Practica's export or API (or mWater's) and upserts by `(tap, period)`, so running it twice causes no duplicates. |
| **Webhook (option A)** | `telemetry/api/views.py`, route `/api/v1/telemetry/webhook/`. It checks a shared secret, stores the payload and enqueues the same processing task. Use it only if Practica supports outbound webhooks. |
| **Rollups** | The same tasks calculate:<br>• **volume**: count × litres per token, written to `WaterSupplyRecord` with `is_daily=True`;<br>• **revenue**: count × token price, written to `Income`, which already has a `water_supplied` field.<br>This replaces data the caretakers now enter by hand, so the reminders `supply_record_notify` and `income_notify` can be turned off for taps that are connected. |
| **Alerts** | They create a `NotificationStore` row and call `sendPushNotification` with `notf_type="tap_alert"`, the same mechanism the existing reminders use. |
| **Read API and screens** | `/api/v1/telemetry/` for per-tap charts in the React dashboard, and a counts view in the Android app. Both follow the existing patterns (`actionNames` + `store/modules`, and Repository + Retrofit service). |

## Questions for Practica before building

1. **Data access.** Does Tap&Track offer an API, a scheduled export or webhooks? Or should we go through mWater's API, given they say they'll be compatible?
2. **Granularity.** Do we get individual dispense events or aggregated counts? And per tap, or per site?
3. **Device health.** Is battery level or last-seen time available? This decides whether the battery alert is possible.
4. **Mapping taps to schemes.** How do Practica's site and tap IDs map onto our `WaterScheme` records?
5. **Volume per token.** Is ~20 L fixed, or configured per tap? Store it per `Tap` either way.
