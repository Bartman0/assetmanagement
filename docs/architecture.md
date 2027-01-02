# Architecture

Runtime view of the Asset Management Tool as defined in the root `docker-compose.yml`, the React frontend and the Android app.

Grey boxes are part of this codebase; the blue box is an external service. The palette matches [architecture-iot.md](architecture-iot.md), where orange marks new functionality.

```mermaid
flowchart TB
    %% ---------- People & clients ----------
    caretaker(["Caretaker"])
    webuser(["Scheme admin / manager"])
    superuser(["Superuser"])
    android["Android app<br/>Kotlin · Retrofit · Room cache"]
    spa["React dashboard<br/>React 19 · TypeScript · Redux"]

    %% ---------- Backend ----------
    subgraph compose["docker-compose"]
        direction TB
        subgraph web["web — Django + DRF"]
            direction LR
            api["/api/v1/<br/>users · config_pannel · finance · maintenance"]
            mainconfig["/main-config/<br/>server-rendered admin UI"]
            tooling["/admin · /swagger"]
        end
        redis[("redis")]
        beat["celery beat<br/>reminder schedule"]
        worker["celery worker<br/>5 reminder tasks"]
        db[("Postgres<br/>app data · beat schedule")]
        media[("media files")]
    end

    fcm{{"Firebase Cloud Messaging"}}

    %% ---------- Flows ----------
    caretaker --> android
    webuser --> spa
    superuser -->|"session login"| mainconfig
    android -->|"REST · JWT · plain HTTP"| api
    spa -->|"REST · JWT"| api
    api --> db
    api --> media
    beat -->|"reads schedule"| db
    beat -->|"enqueue reminders"| redis
    redis --> worker
    worker -->|"NotificationStore"| db
    worker -->|"push · topic = scheme slug"| fcm
    fcm -.->|"push"| android

    %% ---------- Styling (colour-blind safe, same palette as architecture-iot.md) ----------
    classDef existing fill:#F7F7F7,stroke:#6E6E6E,stroke-width:1px,color:#222
    classDef external fill:#D6E9F8,stroke:#0072B2,stroke-width:2px,color:#00304F
    class android,spa,api,mainconfig,tooling,redis,beat,worker,db,media existing
    class fcm external
    style compose fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
    style web fill:#FFFFFF,stroke:#6E6E6E,stroke-width:1px
```

## Notes

- Ports: since React upgrade step 1, nginx is the only way in, on :80 and :443. It serves the built dashboard and forwards `/api/`, `/admin/`, `/main-config/` and the API docs to Django; Postgres and Redis are on an internal network (`docs/plan-react-upgrade.md`, *Production layout*). Before that: dashboard on :3000, Django on :8000. The Android app uses Hilt for dependency injection and keeps tokens in DataStore.
- Both clients use the same `/api/v1/` endpoints. Most URLs are scoped by `{water_scheme_slug}` and `{lang}`.
- The web client keeps its tokens in `localStorage`; the Android client keeps them in DataStore. Neither client uses the refresh token.
- The dashboard calls the relative `/api/v1/` on its own address, so CORS is no longer needed (`CORS_ALLOWED_ORIGINS` is empty by default). Until step 1, `CORS_ALLOW_ALL_ORIGINS = True` let the dashboard on :3000 call the API on :8000.
- The Android app's release builds use the base URL `http://3.110.105.23/api/v1/`, set as `BuildConfig.API_BASE_URL` in `app/build.gradle.kts` (until Android upgrade step 0 it was written into `network/NetworkModule.kt`); debug builds use the local test server.
- Push notifications only go to Android. Each phone subscribes to the topic named after its water scheme's slug when the user logs in.

## Known issues

Found while reviewing the code on 2026-10-18. Ordered by severity.

### Critical

- **Firebase service-account private key committed to the repo.** `backend/asset-management-tool/asset_management_system/pusher.py` contains the full credentials (key ID `1b3fa279…`, account `firebase-adminsdk-8a6v7@assetmanagement-ce2bc.iam.gserviceaccount.com`). The file has been in git history since December 2021, and `origin` is the public GitHub repo `smarttechsolution/assetmanagement`. We haven't checked whether the key is still active: only the GCP project owner can do that, under IAM → Service Accounts → Keys. Whatever that check shows, treat the key as exposed:
  - the project owner deletes the key;
  - load credentials from an environment variable or a secret store;
  - deploy against a Firebase project we own.

  Removing the key from the code doesn't take it out of git history.

### High

- **Other secrets committed:** `backend/asset-management-tool/.env.dev`, `frontend/react-project/.env` and `mobile/access-management-app/app/google-services.json`. Check them, rotate anything real, and move them out of the repo. *(Update 2027-01-01: since React upgrade step 1, `frontend/react-project/.env` only holds the site title.)*
- **Mobile app talks to the server over plain HTTP.** Release builds use the base URL `http://3.110.105.23/api/v1/` (set in `app/build.gradle.kts` since Android upgrade step 0), and `network_security_config.xml` permits cleartext for that IP, `65.0.18.97` and `www.assetmgmttool.com`. Phone numbers, PINs and JWTs therefore cross the network unencrypted.
- ~~**Mobile app logs full request and response bodies, including passwords and tokens.** `NetworkModule.kt` sets OkHttp's `HttpLoggingInterceptor.Level.BODY`, and nothing limits this to debug builds.~~ *(Fixed in Android upgrade step 1: release builds log nothing; debug builds still log bodies.)*
- **Unauthenticated test-push endpoint.** `GET /main-config/notf-test/` (the `test_notif` view in `config_pannel/views.py`) has no login check and is meant to send a test push to every caretaker in every scheme. As written it calls `sendPushNotification` with 7 of its 8 required arguments, so it currently fails with a 500 error before sending anything. A one-line fix would make it an open way to spam every user, so remove the route.
- ~~**The API accepts requests from any origin.** `CORS_ORIGIN_ALLOW_ALL = True` in `settings.py`.~~ *(Fixed in React upgrade step 1: the dashboard calls the API on its own origin, and `CORS_ALLOWED_ORIGINS` is empty by default.)*
- **Tokens are long-lived and never refreshed.** `SIMPLE_JWT` sets access tokens to 10 days and refresh tokens to 100 days, but neither client uses the refresh token. The web client stores tokens in `localStorage`, where any XSS can read them. It also decides whether the user is logged in by checking only the token's shape, not its signature or expiry.

### Medium

- **Push failures are invisible.** `sendPushNotification` wraps everything in a bare `except: pass`, so a revoked key or a bad payload fails without any log entry.
- **Phones keep receiving notifications after logout.** The app subscribes to the scheme's topic at login and never unsubscribes. A phone that logs out or switches scheme probably still gets the old scheme's notifications. Every install is also subscribed to a leftover test topic, `"hello"`.
- **The backend can't message a single device.** The app only logs the FCM token in `onNewToken` and never registers it with the backend, so pushes can only go to a whole scheme's topic.
- **Notifications only run if two manual steps are done.** *(Update 2026-12-31: beat is now its own compose service, `celery-beat`, and the telemetry tasks are seeded by migrations; the reminder tasks still have to be added by hand. See [runbook-tokentap.md](runbook-tokentap.md).)* Nothing in the code creates the `django_celery_beat` `PeriodicTask` rows: no migration, fixture or setup script. Someone has to add them by hand in `/admin`. Celery beat also isn't a compose service. It only runs if `run_ams.sh` is used, which starts a second, detached worker with `-B` inside the `celery` container. A plain `docker-compose up` starts the worker without beat, so no notification tasks ever run, and if that detached process dies nothing restarts it.

### Low / hygiene

- **The API URLs are hardcoded.** The Android base URL is written into the code, and the React API URL is fixed at build time from `.env`. Each environment needs a rebuild, and the app cannot point at a local backend without a code change. *(Update 2027-01-01: the web app no longer has an API URL; since React upgrade step 1 it calls `/api/v1/` on its own origin. The Android base URL is still in the code.)*
- **Leftover debugging code in the frontend.** `services/api-request/api-request.ts` contains a `debugger;` statement and `console.log` calls that print request data. *(Update 2027-01-01: React upgrade step 7 removed one logging loop; the `debugger;` statement and three `console.log` calls remain.)*
- **Two compose files.** There is one at the repo root and one in `backend/asset-management-tool/`, and it isn't clear which is the real one.
- **Mobile writes need a connection.** The Room cache covers reads only, and writes made offline are not queued to send later.

## Android app and the API

Checked on 2027-01-02 by comparing every Retrofit call in the app (the `*Service.kt` files) with the Django routes, and the app's request and response classes with the recorded API contract (`asset_management_system/api_contract.json`). `client_flows()` in `test_api_contract.py` holds the requests the app sends, and `test_android_writes.py` tests its saves. All 30 endpoints the app now calls exist on the server; the 31st, the belt list, is gone from the app (see below).

### Fixed

Everything below was broken in the original code, before any of the upgrades.

- **Maintenance logs could not be saved from the app** (`fix/android-maintenance-log-water-test`). The app sends neither `log_type` nor `is_cost_seggregated`, and it sends the component's ComponentInfo as `component` without `component1`. Every save got a 400 (no `log_type`) or a 500 (the photo folder and the yearly limit check used `component1`). The server now fills these in:
  - `log_type`: `Issue` for a log from the unscheduled list (`?type=not-schedule`), `Maintenance` otherwise; an edit keeps the type it has.
  - `component1`: the component of the ComponentInfo.
  - `is_cost_seggregated`: true when the app sends labour, material or replacement cost (its "extra cost" box).

  The yearly limit now counts only this component's `Maintenance` logs. Dates in Devanagari digits are accepted, because the Nepali responses show a log's date that way and the app sends it back when the log is edited.
- **Water test results could not be saved for a single day** (same branch): the app leaves out an empty `date_to`, and the server crashed on that (500).
- **Saving a water test deleted other schemes' results** (same branch): it replaced the results of that day for every scheme; it now replaces only its own scheme's.
- **Supply belts and estimated households and beneficiaries** (`feature/android-remove-belts-households`). The server stopped storing them in 2023: the `supply-belts` endpoints and the `WaterSupplyRecord` columns were removed. The app still called the belt list (404), sent a belt with supply, water test and maintenance log saves, and made caretakers fill in households and beneficiaries that the server threw away. The app no longer has these fields; this needs a new Android release.

### Still open, harmless

- Three calls leave off the trailing slash (`test-parameter`, `year-intervals/…`, `expense-category/list/…`). Django's `APPEND_SLASH` redirects them, which costs one round trip and only works for GET.
- Some response fields the app declares as always present never arrive: `water_supplied` on expenses, `supply_belt` on the component details, `date_from` in the answer to a water test save. The app doesn't use them where a missing value would crash. The month totals share one class for income and expenses; each endpoint fills in its half, and the app reads that half.
- Closing a month answers `{"data": …}`, not the `message` the app declares; the app doesn't read it.

Neither branch has been tried on a device.
