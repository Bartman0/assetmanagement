# Plan: upgrade Python 3.8 and Django 3.1 to Python 3.14 and Django 5.2 LTS

**Status: plan, not started.** Written on 2026-12-29. Target: Python 3.14.11 (image `python:3.14.11-alpine3.25`) and Django 5.2.20, the latest releases of those series at the time of writing.

## Summary

- **Why.**
  - The backend runs Python 3.8.12, which reached end of life in October 2024. It runs Django 3.1.7, which reached end of life in December 2021.
  - The other 74 pinned packages date from 2021 too: cryptography 35, Pillow 8.3, requests 2.26 and so on.
  - None of these get security fixes any more.
- **Target.** **Python 3.14 with Django 5.2 LTS.**
  - Django 5.2 officially supports Python 3.14 and gets security fixes until April 2028.
  - Python 3.14 gets bug fixes until October 2027 and security fixes until October 2030.
  - Every package the code uses has a release that supports Django 5.2. Two of them don't yet say they support Python 3.14, but their own test runs cover it (see *Package upgrades*).
  - The section *Choice of versions* explains why not Django 6.1 or Python 3.15.
- **Prerequisite.** Django 5.2 needs PostgreSQL 14 or later, and the database runs 13. So **[the PostgreSQL 18 upgrade](plan-postgres-18-upgrade.md) must be done first.**
- **Tested.** On 2026-12-29, on a copy of the code on `feature/mqtt-phase4` with the changes below, against PostgreSQL 18.7:
  - all 119 backend tests pass;
  - no model changes are needed;
  - a database created by the old stack works with the new one: old passwords and old JWT tokens are still accepted;
  - Celery worker and beat start.
- **What changes in the code.** Nine files:
  - the Dockerfile and the requirements;
  - `settings.py`;
  - the move from drf-yasg to drf-spectacular for the API documentation;
  - two small fixes for removed or deprecated Django APIs.
- **What changes in the data.**
  - Nothing in our own tables.
  - `django_celery_beat` brings four migrations whose SQL is empty.
  - Passwords are rehashed with more iterations at each user's next login.
  - No dump and restore is needed.
- **Main risk.**
  - The old code is barely tested: of the 119 tests, 110 are for `telemetry` and 9 for `config_pannel`. `finance`, `maintenance` and `users` have no tests.
  - The Android app and the React frontend depend on the API responses staying the same.
  - So step 1 builds a safety net of API contract tests before anything is upgraded.
- **Downtime.** Minutes. Deploy new images, run `migrate`, start.

## Choice of versions

Support dates, from djangoproject.com/download and devguide.python.org/versions:

| Version | Released | Security fixes until | Supported Python / PostgreSQL |
|---|---|---|---|
| Django 3.1 (now) | August 2020 | ended December 2021 | |
| **Django 5.2 LTS** | April 2025 | **April 2028** | Python 3.10–3.14, PostgreSQL 14+ |
| Django 6.1 | August 2026 | December 2027 | Python 3.12–3.15, PostgreSQL 15+ |
| Django 6.2 LTS | April 2027 (planned) | April 2030 | not published yet |
| Python 3.8 (now) | October 2019 | ended October 2024 | |
| **Python 3.14** | October 2025 | **October 2030** (bug fixes until about October 2027) | |
| Python 3.15 | October 2026 | October 2031 | |

Why **Django 5.2 with Python 3.14**:
- **Support period.** Django 5.2 is supported longer than 6.1: until April 2028, against December 2027.
- **Packages.** The packages we depend on support 5.2. For 6.1 that isn't true yet: simplejwt, django-cors-headers, django-celery-beat and drf-spectacular don't list Django 6.1.
- **Python version.** Python 3.14 is the newest Python that Django 5.2 supports. Django 5.2 does not support 3.15.

**Next step after this one:** Django 6.2 LTS, planned for April 2027 and supported until April 2030. Do that in the second half of 2027, once the packages list it and before 5.2's support ends in April 2028. Python 3.14 can stay, or move to 3.15 at the same time. Django announced an annual release cycle starting with "Django 2028" in January 2028. 6.2 is the last release under the old scheme.

## Package upgrades

The current `requirement.txt` pins all 76 packages, including every indirect dependency as it was in 2021. The new setup splits this into two files:
- `requirements.in`: only the packages the code uses directly, about 20 of them;
- `requirement.txt`: a lock file generated from it, with hashes: `uv pip compile requirements.in --python-version 3.14 --generate-hashes -o requirement.txt`.

The file name `requirement.txt` stays, so the Dockerfile and the docs keep working. All packages install from ready-built wheels on Alpine. The image therefore no longer needs `gcc`, `postgresql-dev`, `cairo-dev` and the other build packages.

**Direct dependencies:**

| Package | Now | Target | Declares support for Django 5.2 / Python 3.14 | What changes for us |
|---|---|---|---|---|
| Django | 3.1.7 | 5.2.20 | yes / yes | See *Code changes* and *Behaviour changes* |
| djangorestframework | 3.11.2 | 3.18.3 | yes / yes | CoreAPI schema support was removed in 3.17, so `DEFAULT_SCHEMA_CLASS` must change |
| djangorestframework-simplejwt | 4.4.0 | 5.5.1 | yes / **3.13 declared** | Needs PyJWT 2. See *Support gaps* below |
| PyJWT | 1.7.1 | 2.15.1 | – / yes | The `import jwt` in `users/api/views.py` is unused: remove it |
| drf-yasg | 1.17.1 | **removed** | Django ≤ 5.2 / Python ≤ 3.13; tested only with DRF ≤ 3.16 | Replaced by drf-spectacular |
| drf-spectacular | – | 0.30.0 | yes / yes | New. Serves `/schema/`, `/swagger/` and `/redoc/` |
| coreapi, coreschema | 2.3.3, 0.0.4 | **removed** | Python ≤ 3.6 | No longer used |
| django-cors-headers | 3.7.0 | 4.9.0 | yes / yes | Rename `CORS_ORIGIN_ALLOW_ALL` to `CORS_ALLOW_ALL_ORIGINS`. The old name still works as an alias |
| django-crispy-forms | 1.13.0 | 2.7 | yes / yes | The Bootstrap 4 templates moved to a separate package |
| crispy-bootstrap4 | – | 2026.2 | yes / **3.13 declared** | New. Its own test runs cover Python 3.14 |
| django-filter | 2.4.0 | 26.2 | yes / yes | None. We already use `filterset_fields` |
| django-timezone-field | 4.2.1 | 7.2.2 | yes / yes | Returns `zoneinfo` instead of `pytz`. See *Behaviour changes* |
| django-celery-beat | 2.2.1 | 2.9.0 | yes / yes | Four migrations with empty SQL |
| celery | 5.2.7 | 5.7.0 with the `[redis]` extra | – / yes | **Install as `celery[redis]`.** Without it, `packaging` is missing and the worker crashes at start (found in the test) |
| redis | 3.5.3 | 8.2.1 | – / yes | Comes with `celery[redis]` |
| firebase-admin | 5.0.3 | 7.8.0 | – / yes | We only use `messaging.send()` with one `Message`. Must be tested with a real device (step 4) |
| psycopg2-binary | 2.8.5 | **replaced** by `psycopg[binary]` 3.3.11 | – / yes | Django 5.2 supports psycopg 3. The `ENGINE` setting stays the same |
| Pillow | 8.3.2 | 13.0.0 | – / yes | `maintenance/api/utils.py` uses only `open`, `convert` and `save`, which are unchanged |
| humanize | 3.11.0 | 4.17.0 | – / yes | |
| nepali-datetime | 1.0.7 | 1.0.8.5 | – / – | Pure Python, used for the Bikram Sambat dates. Covered by the API tests in step 1 |
| python-decouple | 3.3 | 3.8 | – / – | |
| paho-mqtt | 2.1.0 | 2.2.0 | – / yes | The `run_mqtt_ingest` command starts. Covered by the telemetry tests |
| python-dateutil | 2.8.2 | 2.9.0.post0 | – / yes | |
| requests | 2.26.0 | 2.34.2 | – / yes | |

Also dropped: `pytz`, which `django-timezone-field` and Django no longer need, and `pusher-push-notifications`, which the code doesn't import. The remaining indirect dependencies (Google libraries, grpcio, cryptography and so on) come from the lock file.

**Support gaps.** Two packages don't declare everything we use:
- **simplejwt 5.5.1** (July 2025) declares Python up to 3.13 and Django up to 5.2. Its own test runs cover Python 3.14 with Django 5.2, but only with DRF 3.15 and 3.16, not with DRF 3.17 or 3.18. Our tests, and the check with old tokens, pass on DRF 3.18.
  - Fallback if a problem shows up: pin DRF 3.16.1. That keeps simplejwt inside its tested range, but DRF 3.16 gets no more fixes and doesn't declare Python 3.14.
  - The project has released nothing since July 2025, so watch it. drf-spectacular and DRF itself are actively released.
- **crispy-bootstrap4** declares Python up to 3.13, but its test runs cover 3.14 with Django 5.2. It only renders four admin forms.

## Code changes

All of these were made in the test copy, and the tests pass with them.

1. **`Dockerfile`:**
   - base image `python:3.14.11-alpine3.25`, the same Alpine as the PostgreSQL 18 image;
   - drop the `apk add` of build tools;
   - use `ENV KEY=value` (the old `ENV KEY value` form is deprecated in Docker);
   - fix `WORKDIR ./asset-management-tool` to an absolute path.

   `web`, `celery` and `mqtt-ingest` all build from this one Dockerfile.
2. **Requirements:** `requirements.in` plus the locked `requirement.txt`, as described above.
3. **`asset_management_system/settings.py`:**
   - `INSTALLED_APPS`: replace `'drf_yasg'` with `'drf_spectacular'`, and add `'crispy_bootstrap4'`;
   - `REST_FRAMEWORK['DEFAULT_SCHEMA_CLASS'] = 'drf_spectacular.openapi.AutoSchema'`;
   - `CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap4'`;
   - `SPECTACULAR_SETTINGS` with the title, description, version and licence that are in `urls.py` now;
   - `DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'`. This keeps the integer primary keys as they are and silences warning W042. Without it, a later `makemigrations` could propose `BigAutoField` for every model;
   - remove `USE_L10N` (removed in Django 5.0, where localisation is always on);
   - rename `CORS_ORIGIN_ALLOW_ALL` to `CORS_ALLOW_ALL_ORIGINS`.
4. **`users/models.py`:** `ugettext_lazy` → `gettext_lazy` (removed in Django 4.0).
5. **API documentation, from drf-yasg to drf-spectacular:**
   - `asset_management_system/urls.py`: `SpectacularAPIView` at `/schema/`, `SpectacularSwaggerView` at `/swagger/`, `SpectacularRedocView` at `/redoc/`;
   - `telemetry/api/views.py`: `swagger_auto_schema` becomes `extend_schema`, and `openapi.Parameter` becomes `OpenApiParameter`. This is a mechanical change in five places;
   - `telemetry/test_api.py` (`SwaggerTests`) reads `/schema/?format=json`. The paths in the schema now include the `/api/v1` prefix.

   What this changes for users:
   - The schema becomes OpenAPI 3 instead of Swagger 2.
   - The old JSON address `/swagger/?format=openapi` is replaced by `/schema/`.
   - drf-spectacular warns about some 20 old views without a serializer (reports, bulk delete), and they are missing from the docs. That doesn't affect the API itself, and they can be annotated later.
   - Decision needed: drf-spectacular loads Swagger UI from a CDN by default, whereas drf-yasg shipped it with the package. To keep serving it from our own server, add `drf-spectacular-sidecar`.
6. **`config_pannel/models.py:41`:** `super().save(force_insert, force_update, *args, **kwargs)` passes positional arguments. Django 5.2 warns about this, and Django 6.0 removes it. Pass them as keywords now, so the step to 6.2 is easier.

Checked and **not needed**:
- no `url()` routes;
- no `request.is_ajax()`;
- no `pytz` calls (`localize`, `normalize`, `.zone`);
- no `JSONField` or `index_together`;
- no storage settings;
- no `LogoutView`: logout is our own view;
- no Python modules that were removed between 3.8 and 3.14 (`distutils`, `imp`, `cgi`, `asyncore`), and no `utcnow()`.

All `.py` files compile under Python 3.14 with warnings turned into errors, so there are no invalid escape sequences.

Optional, as a second pair of eyes: run `django-upgrade --target-version 5.2` and `pyupgrade --py314-plus` on the code. They rewrite old forms automatically, and the diff shows anything the search above missed.

## Behaviour changes to know about

- **Time zones.**
  - With `django-timezone-field` 7, `WaterScheme.timezone` is a `zoneinfo.ZoneInfo` instead of a `pytz` time zone.
  - Tested: midnight in Asia/Kathmandu gives `+05:45`. The `pytz` object on its own shows the historical `LMT+5:41`; Django 3.1's `make_aware` corrected that.
  - Django 5 has no `pytz` support at all, so this upgrade is required.
  - The telemetry code (`telemetry/api/views.py`) uses only `timezone.localtime` and `timezone.make_aware`, which work with `zoneinfo`.
- **Passwords.**
  - Django 5.2 hashes passwords with PBKDF2 at 1,000,000 iterations instead of 216,000.
  - Existing hashes keep working, and each one is rehashed at the user's next login (tested). A login costs a little more CPU.
  - The iteration count is stored in each hash, so Django 3.1 can still check the new hashes after a rollback.
- **JWT tokens.**
  - A token issued by the old stack (simplejwt 4.4 with PyJWT 1.7) is accepted by the new one (tested), so mobile users stay logged in.
  - Both stacks use HS256 with the same `SECRET_KEY`.
- **CSRF (Django 4.0).**
  - Django now also checks the `Origin` header.
  - If production runs behind an HTTPS proxy, set `CSRF_TRUSTED_ORIGINS = ['https://<host>']` (the scheme is now required) and `SECURE_PROXY_SSL_HEADER`. Otherwise logins to `/admin/` and `/main-config/` fail with 403.
  - The React frontend and the Android app send a bearer token, so CSRF doesn't apply to them.
- **Forms (Django 5.0).**
  - `{{ form }}` now renders with `<div>`s instead of a table.
  - Our four forms use `|crispy`, so they don't change.
  - The Django admin looks somewhat different (redesign in 4.x, dark mode).
- **DRF 3.11 → 3.18.**
  - Seven releases of small changes to validation, serializer fields and error messages.
  - Which of them affect our responses can only be found by testing. That is the job of the contract tests in step 1.

## Data and database

- **Our own tables:** no change. `makemigrations --check` finds nothing with the new packages.
- **Django's own apps** (`auth`, `admin`, `sessions`, `contenttypes`): no new migrations between 3.1 and 5.2.
- **`django_celery_beat`:** migrations `0016` to `0019`. `sqlmigrate` shows they contain no SQL; they only change Django's record of the fields (choices, help texts, options). The old code works with a database that has them applied.
- **Passwords:** rehashed at login, as described above.
- **Prerequisite:** PostgreSQL 14 or later. Django 5.2 was tested against 18.7.
- **No dump and restore.** Make a backup before the deploy anyway (step 5).

## Compatibility check: what was tested

All tests ran on 2026-12-29 on a laptop:
- the image `python:3.14.11-alpine3.25` with the target packages;
- a copy of the code on `feature/mqtt-phase4` with the code changes above;
- throwaway PostgreSQL 18.7 and Redis containers.

The repository and the local development database were not touched. The containers, network and image were removed afterwards.

| Test | Result |
|---|---|
| Image build with the target packages | **OK.** All wheels, no compiler needed |
| `manage.py check` | **OK.** No issues |
| `manage.py makemigrations --check` | **OK.** No changes |
| Full test suite (119 tests) | **OK.** One deprecation warning: `config_pannel/models.py:41`, code change 6 |
| Database created and seeded by the old stack (Python 3.8, Django 3.1.7), then the new stack runs `migrate` | **OK.** Only `django_celery_beat` 0016–0019, with empty SQL |
| Old user's password on the new stack | **OK.** Accepted and rehashed to 1,000,000 iterations |
| JWT access token issued by the old stack, sent to `/api/v1/telemetry/devices/` on the new stack | **OK.** 200 |
| `WaterScheme.timezone` read from the old data | **OK.** `ZoneInfo('Asia/Kathmandu')`, midnight is `+05:45` |
| Celery worker with beat (`celery -A config_pannel worker -B`) | **OK** with `celery[redis]`; **fails** without the extra (`No module named 'packaging'`) |
| `manage.py run_mqtt_ingest --help` | **OK** |
| All `.py` files compiled under Python 3.14 with warnings as errors | **OK.** 0 problems |

**Not tested:**
- Push notifications to a real device. The current Firebase key is leaked and must not be used; see *Known issues* in architecture.md.
- The React frontend and the Android app against the new backend.
- The old stack accepting tokens issued by the new stack, which matters for rollback.

## Remaining risks

- **Low test coverage of the old code.** `finance`, `maintenance` and `users` have no tests, and `config_pannel` has 9. Breakage in a rarely used endpoint would show up only in production. Step 1 deals with this.
- **simplejwt** is outside its declared range (Python 3.14, DRF 3.18) and hasn't had a release since July 2025. See *Support gaps*.
- **How production runs is unknown**, as in the PostgreSQL plan: the compose file uses `runserver`, and we don't know whether there is an HTTPS proxy. That decides whether the CSRF settings are needed.

## Steps

### Step 0: prerequisite

The [PostgreSQL 18 upgrade](plan-postgres-18-upgrade.md) is done. Django 5.2 doesn't run on PostgreSQL 13.

### Step 1: safety net of API contract tests (on the current stack)

Write tests for the endpoints the clients use, on the **current** Django 3.1 stack, so that the same tests show any difference after the upgrade:
- **Android app:** 27 calls in the Retrofit services under `mobile/access-management-app/app/src/main/java/com/prologic/assetManagement/*/data/` (`AuthService`, `CashbookService`, `WaterService`, `MaintenanceService`, `NotificationService`).
- **React frontend:** about 39 endpoint paths in `frontend/react-project/src/store/modules/`.
- **For each endpoint:** status code, the response's field names and types, and the error format for a bad request (`NON_FIELD_ERRORS_KEY = 'error'`). Cover:
  - login (web and mobile), and the token in the response;
  - a supply record, income and expenditure;
  - a maintenance log with an image upload, which goes through Pillow;
  - the reports with Bikram Sambat dates.
- **Test data:** use a fixture with one scheme in the English calendar and one in the Nepali calendar.

**Done when:** the tests pass on the current stack and cover every endpoint the two clients call.

### Step 2: make the changes

On a new branch, apply the code changes above and generate the lock file. Commit in small steps: requirements and Dockerfile, then settings, then the drf-spectacular move. That way the history shows which step broke what.

### Step 3: check

```sh
docker compose build web celery
docker compose run --rm web python manage.py check
docker compose run --rm web python manage.py check --deploy          # production settings: shows what is still missing
docker compose run --rm web python manage.py makemigrations --check --dry-run
docker compose run --rm web python -W error::DeprecationWarning manage.py test
```

Running the tests with deprecation warnings as errors also catches what Django 6 will remove, so step 6.2 starts clean.

**Done when:** all checks pass and the contract tests from step 1 pass unchanged.

### Step 4: rehearse on a copy of production

On a test server with a copy of the production database, after its PostgreSQL 18 upgrade:
1. Deploy the new images and run `migrate`.
2. Click through `/main-config/`, `/admin/` and the React dashboard.
3. Point a test build of the Android app at it. Log in with an existing account and an existing token, save a supply record, and upload a maintenance photo.
4. Send a push notification to a test device with a **new** Firebase key, not the leaked one.
5. Check that Celery beat runs the reminder tasks and `telemetry.silence_check`, and that `mqtt-ingest` connects.

**Done when:** everything above works, and we know whether the CSRF settings are needed.

### Step 5: deploy

1. Back up the database with `pg_dump` 18, as in step 3.2 of the PostgreSQL plan.
2. Build the new images for `web`, `celery` and `mqtt-ingest`.
3. Stop `mqtt-ingest`, `celery` and `web`. The MQTT broker queues telemetry for up to an hour.
4. Run `docker compose run --rm web python manage.py migrate`.
5. Start `web` and `celery` (with the worker and beat command from `run_ams.sh`), then `docker compose --profile ingest up -d mqtt-ingest`.
6. Smoke test as in step 4, points 2 and 3.

### Step 6: rollback (if needed)

Redeploy the previous images. The database stays compatible:
- the four migrations change nothing in the tables;
- Django 3.1 can check the rehashed passwords;
- our own tables didn't change.

Not tested: whether the old stack accepts JWT tokens issued by the new one. If it doesn't, mobile users have to log in again once.

### Step 7: clean up and follow-up

- Update the README's setup instructions (Python version).
- Plan **Django 6.2 LTS** for the second half of 2027, once simplejwt, django-cors-headers, django-celery-beat and drf-spectacular list it.
- Outside this upgrade, but worth doing with it:
  - run production on a WSGI server (gunicorn) instead of `runserver`;
  - move `SECRET_KEY` out of `settings.py`;
  - rotate the Firebase key (see *Known issues* in architecture.md).

## Sources

- [Django download page](https://www.djangoproject.com/download/): supported versions, end of support for 3.1, 5.2, 6.1 and 6.2
- [Django 5.2 databases](https://docs.djangoproject.com/en/5.2/ref/databases/) and [Django 6.1 databases](https://docs.djangoproject.com/en/6.1/ref/databases/): PostgreSQL 14+ and 15+
- [Django 6.1 release notes](https://docs.djangoproject.com/en/6.1/releases/6.1/): supported Python versions
- [Django is moving to an annual release cycle](https://www.djangoproject.com/weblog/2026/aug/10/annual-release-cycle/)
- [Python versions](https://devguide.python.org/versions/): status and end of life of 3.8, 3.14 and 3.15
- [DRF release notes](https://www.django-rest-framework.org/community/release-notes/): 3.17 drops CoreAPI and adds Django 6.0 and Python 3.14
- [django-cors-headers changelog](https://github.com/adamchainz/django-cors-headers/blob/main/CHANGELOG.rst): setting renames, old names kept as aliases
- PyPI pages of each package (version, declared Django and Python versions), and the `tox.ini` of [simplejwt](https://github.com/jazzband/djangorestframework-simplejwt), [drf-yasg](https://github.com/axnsan12/drf-yasg), [drf-spectacular](https://github.com/tfranzel/drf-spectacular) and [crispy-bootstrap4](https://github.com/django-crispy-forms/crispy-bootstrap4) for what each project actually tests
