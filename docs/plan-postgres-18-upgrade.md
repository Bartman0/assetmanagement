# Plan: upgrade PostgreSQL from 13.0 to 18

**Status: code done, production not yet upgraded.** Written on 2026-12-29. Target image: `postgres:18.7-alpine`, the latest 18.x release at the time of writing.

Done on 2026-12-29:
- **Compose files:** both now use `postgres:18.7-alpine` on the volume `postgres18_data_ams`. They keep `postgres_data_ams` for rollback.
- **Script:** `tools/pg18_upgrade.sh` runs step 1 (`inventory`) and steps 3.1 to 3.8 (`cutover`).
- **`.gitignore`:** now ignores `backups/`.
- **Local rehearsal:** the cutover ran on the local development database; see *Local rehearsal* under step 2.

Still to do: steps 1 to 3 on production, then the clean-up in step 5. Fresh installations need nothing: `run_ams.sh` starts PostgreSQL 18 on an empty volume.

## Summary

- **Why.** The database runs `postgres:13.0-alpine`. PostgreSQL 13 reached end of life in November 2025 and gets no more security fixes. On top of that, 13.0 is the very first 13 release, so it also misses every 13.x bug-fix release.
- **What changes in the code.** One line per compose file for the image, plus a different volume and mount path. Both `docker-compose.yml` and `backend/asset-management-tool/docker-compose.yml` define the database.
- **How the data moves.** Logical dump and restore:
  1. dump the 13 database with the PostgreSQL 18 `pg_dump`;
  2. restore it into a new, empty PostgreSQL 18 data volume.

  The old volume stays untouched, so rollback is just switching back to it.
- **Compatibility.** Tested on 2026-12-29. The application needs **no code changes**:
  - all 119 backend tests pass against PostgreSQL 18.7, with the code on `feature/mqtt-phase4` (MQTT phases 1 to 3);
  - a seeded 13.0 database restored into 18.7 without errors, and Django works against it (details below).
- **What makes this more than a backup and restore.** Four things. The 18 image keeps its data in a different place. The new server stores passwords differently. The rules for creating tables in the `public` schema changed. And the dump must be made with the new `pg_dump`. The section *Special actions* describes them.
- **Downtime.** The application must be stopped from the start of the dump until the restore is checked. How long that takes depends on the database size. The rehearsal on a copy of production (step 2) measures it. A database of a few hundred MB takes minutes.

## Current and target situation

| | Now | Target |
|---|---|---|
| Image | `postgres:13.0-alpine` (Alpine 3.12, released September 2020) | `postgres:18.7-alpine` (Alpine 3.25) |
| Data directory (`PGDATA`) | `/var/lib/postgresql/data` | `/var/lib/postgresql/18/docker` |
| Volume mount | `postgres_data_ams:/var/lib/postgresql/data/` | `postgres18_data_ams:/var/lib/postgresql` |
| Password storage | md5 (`password_encryption = md5`) | scram-sha-256 |
| Login rule for network connections in the image's `pg_hba.conf` | `host all all all md5` | `host all all all scram-sha-256` |
| Data checksums | off | on (default for new clusters since 18) |
| Owner of schema `public` | the bootstrap superuser, and anyone may create tables in it | `pg_database_owner`, and only the database owner and superusers may create tables |
| Extensions | `plpgsql` only | `plpgsql` only |

The application side doesn't change:

| Part | Version |
|---|---|
| Django | 3.1.7 |
| psycopg2 | 2.8.5, built against libpq 13.12 from Alpine 3.14 in the backend image |
| Database user | `amsuser`, superuser and owner of database `ams` (created by the image from `POSTGRES_USER`) |

## Compatibility check

### What was tested

All tests ran on 2026-12-29 in throwaway containers on a laptop. The test suite last ran with the code on `feature/mqtt-phase4`; the other checks ran with the code on `feature/mqtt-phase1`, which has the same tables apart from the later telemetry migrations. The local development database was not touched.

| Test | Result |
|---|---|
| Change only the image tag and keep the old mount at `/var/lib/postgresql/data` | **The 18 container refuses to start.** It detects data at the old location and prints a message about `pg_upgrade` and the new mount. Nothing is changed or lost. |
| Full backend test suite (`manage.py test`, 119 tests) against 18.7. This creates the whole schema from all migrations, including `telemetry` migrations `0001` to `0003` and `config_pannel` migration `0064`, and covers the MQTT ingest service, tap alerts and the telemetry API. | **OK** |
| Django logs in to 18 with the new default scram-sha-256 password | **OK.** libpq 13 supports SCRAM, and libpq 10 or later is required. |
| Rehearsal:<br>1. 13.0 database, migrated with Django and seeded with a water scheme, 30 supply records, a superuser and a beat task;<br>2. dump with `pg_dump` 18;<br>3. restore with `pg_restore --exit-on-error` into 18.7. | **OK.** No errors. |
| Restored database: same number of tables (51), rows, applied migrations (164), primary keys, foreign keys, unique and check constraints, and indexes (128) as the source | **OK** |
| Django against the restored database: `migrate --plan` reports nothing to do; the next new row gets id 31 after 30 restored rows, so the sequences came across; password login works; `DISTINCT ON` queries work | **OK** |

### Changes between 13 and 18, and whether they matter here

From the "Migration to version X" sections of the release notes for 14 to 18, checked against this codebase. The app uses only the Django ORM. There are no `RunSQL` migrations, no raw SQL, no stored functions and no extensions beyond `plpgsql`.

| Version | Change | Relevant here? |
|---|---|---|
| 14 | The default `password_encryption` changed from md5 to scram-sha-256. From 14 on, the Docker image also writes `scram-sha-256` into `pg_hba.conf`. | **Yes.** See *Special actions*, point 2. |
| 14 | Postfix operators, the `!` factorial operator and some old functions were removed | No. Not used. |
| 15 | No more `CREATE` on schema `public` for everyone. The schema is now owned by `pg_database_owner`. | **Yes, minor.** See *Special actions*, point 3. |
| 15 | Old Boolean-like settings such as `stats_temp_directory` were removed | No. We don't use a custom `postgresql.conf`. |
| 16 | `promote_trigger_file` and `vacuum_defer_cleanup_age` were removed, and some role rules changed (`CREATEROLE`) | No. One user, no replication. |
| 17 | Maintenance operations (`VACUUM`, `ANALYZE`, `CREATE INDEX`) run with a safe `search_path` | No. There are no functions in indexes or expressions. |
| 18 | **The Docker image keeps its data under `/var/lib/postgresql/18/docker`, and the volume is declared at `/var/lib/postgresql`** | **Yes.** See *Special actions*, point 1. |
| 18 | New clusters have data checksums on by default | Only for the `pg_upgrade` route (see the end of *Special actions*). A dump and restore doesn't care. |
| 18 | Setting md5 passwords is deprecated and gives a warning. Removal is planned for a later major version. | Not for us, because we move to SCRAM. Keep it in mind for any role created by hand. |
| 18 | `NOT NULL` constraints are now stored in `pg_constraint` | No impact on the app. In the rehearsal, `pg_constraint` showed 269 extra rows of type `n`. Monitoring or tools that count constraints will see a jump. |
| 18 | Asynchronous I/O (`io_method = worker` by default), new statistics and planner changes | No changes needed. Run `ANALYZE` after the restore (step 3.6). |
| Image | Alpine 3.12 to 3.25, and builds with ICU and LLVM (JIT) | No impact. Encoding (UTF8) and collation (`en_US.utf8`, provider libc) stay the same, and a restore rebuilds every index anyway. |

### Remaining risks

- **We don't know how production runs the database.** This plan assumes production uses the `db` service from this repo's compose file (deployed with `run_ams.sh`). If production uses a managed database such as Amazon RDS, the steps are different: that becomes a managed major-version upgrade, but the compatibility findings still apply. Step 1 checks this.
- **Django 3.1 is old.** It has been past end of life since December 2021. It works with 18 in the tests above, but it isn't officially tested against 18. The test suite covers little of the old code: of the 119 tests, 110 are for the new `telemetry` app and 9 for `config_pannel`, and `finance`, `maintenance` and `users` have none. The rehearsal on a copy of production (step 2) includes clicking through the dashboard and the app.
- **Other roles in production.** If production has roles other than `amsuser`, created by hand for backups or reporting, they have to be created again (step 1 lists them).

## Special actions (beyond a backup and restore)

These steps are needed on top of "dump the data and load it again". Skipping one of them makes the upgrade fail or leaves a working but weaker setup.

### 1. Move to a new volume and a new mount path

The PostgreSQL 18 image keeps its data in `/var/lib/postgresql/18/docker` and declares its volume at `/var/lib/postgresql`. The old mount, `postgres_data_ams:/var/lib/postgresql/data/`, stops the 18 container from starting (tested).

- Create a **new** named volume, `postgres18_data_ams`, mounted at `/var/lib/postgresql`. Don't reuse the old volume: a data directory from 13 can't be opened by 18, and the old volume is our rollback.
- Don't use the workaround of setting `PGDATA=/var/lib/postgresql/data`. It keeps the old layout, and the next major upgrade would hit the same problem.
- Keep `postgres_data_ams` in the `volumes:` list until the rollback period is over (step 5), so that rolling back is only a change of mount. No service uses it any more, so `docker compose down -v` leaves it alone. It is still best not to use `-v` during this period: it deletes the new volume.

### 2. Recreate the login role, don't copy it

PostgreSQL 13 stored `amsuser`'s password as an md5 hash, and the 13 image allowed md5 logins. From 14 on, the image writes `scram-sha-256` into `pg_hba.conf`. A role copied over with its md5 hash (for example with `pg_dumpall --globals-only`) **can't log in** under that rule.

- Don't restore roles. Dump only the `ams` database, with `--no-owner --no-privileges`. The 18 image creates `amsuser` with a SCRAM password from `POSTGRES_USER`/`POSTGRES_PASSWORD` on its first start.
- Use the same password as now, so `.env.dev` and the `DATABASE_*` settings stay valid. (Passwords in the compose file and `.env.dev` are a known issue in [architecture.md](architecture.md); fix that separately.)
- Every client must support SCRAM, which means libpq 10 or later. The backend image has libpq 13.12, so that's fine. Backup scripts or database tools used against production need checking too.
- Create any other production roles from step 1 again with new passwords.

### 3. Check who may create tables in `public`

Since 15, only the database owner and superusers may create tables in `public`. A database created by the 18 image gets this new default. Restoring with `--no-privileges` doesn't change it.

- `amsuser` owns `ams` and is a superuser, so Django migrations keep working (tested: `has_schema_privilege('amsuser','public','CREATE')` is true).
- If production uses a different, non-superuser application role, make it the owner of the database (`ALTER DATABASE ams OWNER TO <role>`). Don't grant `CREATE` on `public` to everyone.

### 4. Make the dump with the PostgreSQL 18 tools

A newer `pg_dump` can read an older server, but not the other way round, and the newer one knows how to dump in a form the new server accepts.

- Run `pg_dump` from a `postgres:18.7-alpine` container against the running 13 server, not `docker compose exec db pg_dump`, which would use the 13.0 binary.
- Use the custom format (`-Fc`). It's compressed, `pg_restore` can check it, and `pg_restore --exit-on-error` stops at the first error instead of leaving a half-restored database.

### 5. Stop everything that writes, and refresh the statistics afterwards

- Stop `web`, `celery`, `celery-beat` and `mqtt-ingest` before the dump. Celery beat is its own compose service, `celery-beat`, since MQTT phase 8 (see [runbook-tokentap.md](runbook-tokentap.md)). Older installations ran it inside the `celery` container, started by `run_ams.sh` with `worker -B --detach`; stopping `celery` ends that one too. Never start beat both ways: two beats send every scheduled task, and every reminder, twice. Otherwise rows written during the dump are lost. `mqtt-ingest` writes all the time, whenever a device publishes, so it matters most.
- What stopping `mqtt-ingest` means for telemetry:
  - The service keeps a persistent broker session (`MQTT_SESSION_EXPIRY`, default 3600 s). The broker queues our messages while the service is stopped and delivers them when it reconnects. If the cutover takes longer than the session expiry, the session and its queued messages are gone, and telemetry from the outage is lost. If the rehearsal shows a longer downtime, raise `MQTT_SESSION_EXPIRY` in `.env.mqtt` a day before the cutover, if Practica's broker allows it, and restart the service once so the new value applies.
  - The devices send `ts = 0`, so queued messages get the time they arrive as their event time, not the time they were sent. Messages in the first `MQTT_DELAYED_WINDOW` seconds (default 30) after the service resumes its session are marked `delayed`. That covers the queued burst. So readings from the outage are kept, but bunched at the restart time.
  - The 15-minute silence check doesn't open alerts during the outage: when no device at all has been heard from recently, it assumes the problem is ours and skips.
- Celery beat catches up on missed reminder runs at its next start.
- A restore doesn't bring the planner's statistics with it. Run `vacuumdb --analyze-in-stages` right after the restore, so the first queries aren't slow.

### Not chosen: `pg_upgrade` in place

`pg_upgrade --link` would avoid copying the data, but here it would need extra special actions:

- both the 13 and 18 binaries in one container (for example the community image `tianon/postgres-upgrade:13-to-18`);
- moving the old data into the new `13/docker` layout;
- `initdb --no-data-checksums` for the new cluster, because 13 had checksums off and `pg_upgrade` needs both to match;
- a reindex of text indexes, because the operating system's libc goes from Alpine 3.12 to 3.25.

For a database of this size, dump and restore is simpler, more thoroughly tested here, and keeps the old volume untouched. Only consider `pg_upgrade` if step 2 shows that the dump and restore takes too long.

## Steps

### Step 1: inventory production

On the production host, with the application still running:

```sh
docker compose exec db psql -U amsuser -d ams \
  -c "select version()" \
  -c "select pg_size_pretty(pg_database_size('ams'))" \
  -c "\du" -c "\dx" -c "\l"
docker compose config --volumes
docker volume ls
```

Write down:
- the version: should be 13.0;
- the database size: this sets the downtime;
- the roles: anything besides `amsuser` must be recreated;
- the extensions: should only be `plpgsql`;
- the encoding and collation: should be UTF8 and `en_US.utf8`;
- the name of the compose network, `<project>_default`, needed in step 3.

If production doesn't run the `db` service, stop here and adapt the plan (see *Remaining risks*).

**Done when:** the facts above are written in this plan, or in the ticket for the upgrade.

### Step 2: rehearse on a copy of production

1. Make a dump of production as in step 3.2, without stopping the application. This is only a rehearsal.
2. On a laptop or test server, run the 18 compose configuration from step 3.3 with an empty volume. Restore the dump as in steps 3.4 to 3.6, and time each step.
3. Run the checks from step 3.7, and click through the React dashboard and the Android app against this environment.

**Done when:** the restore runs without errors, all checks pass, and we know the downtime to announce.

**Local rehearsal (2026-12-29).** `tools/pg18_upgrade.sh cutover` on the local development database:
- **Size:** 15 MB, 51 tables, about 20,000 telemetry readings from the simulator.
- **Duration:** the whole run, from stopping the writers to starting them again, took 7.5 seconds.
- **Checks:**
  - row counts match for all 51 tables;
  - `password_encryption` is `scram-sha-256` and data checksums are on;
  - `migrate --plan` has nothing to do.
- **Afterwards:**
  - `mqtt-ingest-sim` resumed its broker session and kept storing readings;
  - Django reports server version 18.0.7;
  - all 119 tests pass.
- **Untouched:** the old volume `assetmanagement_postgres_data_ams`.

This doesn't replace the rehearsal on a copy of production. That one measures the real size and covers the React dashboard and the Android app.

### Step 3: cutover

Run from the repository root on the production host, after deploying the commit with the new compose file. Deploying it doesn't touch the running 13 container: compose only recreates `db` at the next `up`.

**`tools/pg18_upgrade.sh cutover` runs steps 3.1 to 3.8 below in one go.** It first checks four things, and stops before changing anything if one fails:
- the compose file points at 18;
- the running server is 13;
- the new volume doesn't exist yet;
- it can find the network and password itself.

It stops only the writers that are running, and starts the same ones again at the end. If the row counts differ, it stops with the application still down, ready for a rollback (step 4).

The commands below are what it runs, for reference or for running by hand. `<net>` is the compose network from step 1, and `$DB_PASSWORD` is the current database password.

**3.1 Announce and stop the writers**

```sh
docker compose stop mqtt-ingest web celery celery-beat frontend
docker compose ps    # only db and redis may still be running
```

Note the time: the broker queues telemetry for `MQTT_SESSION_EXPIRY` seconds (default one hour) from now. See *Special actions*, point 5.

**3.2 Dump with the 18 tools**

```sh
mkdir -p backups
docker run --rm --network <net> -e PGPASSWORD="$DB_PASSWORD" -v "$PWD/backups:/backups" \
  postgres:18.7-alpine \
  pg_dump -h db -U amsuser -d ams -Fc --no-owner --no-privileges \
  -f /backups/ams-pg13-$(date +%Y%m%d-%H%M).dump
```

As an extra safety net, also keep a plain dump made by the 13 tools themselves, including roles:

```sh
docker compose exec -T db pg_dumpall -U amsuser > backups/ams-pg13-full-$(date +%Y%m%d-%H%M).sql
```

Save the per-table row counts of the old database (the query is in step 3.7) to `backups/counts-13.txt`.

**3.3 Stop the old database and switch the compose files**

```sh
docker compose stop db
```

In **both** `docker-compose.yml` and `backend/asset-management-tool/docker-compose.yml`:

```yaml
  db:
    image: postgres:18.7-alpine
    volumes:
      - postgres18_data_ams:/var/lib/postgresql
    # environment: unchanged (POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB)

volumes:
  postgres_data_ams:      # PostgreSQL 13 data: keep until the rollback period is over
  postgres18_data_ams:
```

The change to the compose files goes through a normal pull request before the cutover. On the day, only the deploy happens.

**3.4 Start PostgreSQL 18 and restore**

```sh
docker compose up -d db
docker compose exec db pg_isready -U amsuser          # repeat until "accepting connections"
docker compose cp backups/ams-pg13-<timestamp>.dump db:/tmp/ams.dump
docker compose exec db pg_restore -U amsuser -d ams --no-owner --no-privileges --exit-on-error /tmp/ams.dump
```

**3.5 Recreate other roles** from step 1, with SCRAM passwords, if there are any.

**3.6 Refresh the statistics**

```sh
docker compose exec db vacuumdb -U amsuser -d ams --analyze-in-stages
```

**3.7 Check before starting the application**

```sh
# Exact row count per table. Run it on the old database before step 3.3 and on the new one now, then compare.
docker compose exec -T db psql -U amsuser -d ams -tA -c "
  select table_name, (xpath('/row/c/text()', query_to_xml(
    format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
  from information_schema.tables
  where table_schema = 'public' and table_type = 'BASE TABLE' order by 1" > backups/counts-18.txt
diff backups/counts-13.txt backups/counts-18.txt && echo "row counts match"

docker compose exec db psql -U amsuser -d ams -c "select version()" -c "show password_encryption"
docker compose run --rm web python manage.py migrate --plan    # expect: No planned migration operations.
```

**3.8 Start the application and do a smoke test**

```sh
docker compose up -d web celery celery-beat frontend    # beat is its own service; never also start a worker with -B
docker compose --profile ingest up -d mqtt-ingest
docker compose logs -f mqtt-ingest    # expect "resumed session: queued messages follow", then a message count
```

If the log says `new session` instead, the broker session expired during the cutover, and the telemetry from the outage is lost. Note the gap in the change log.

Then:
- log in to `/main-config/` and to the dashboard;
- open a scheme's supply report;
- in the admin, check that devices' `last_seen_at` is after the restart and that new readings arrive;
- in the Android app, log in and save a test supply record, then delete it.

**Done when:** the row counts match, `migrate --plan` has nothing to do, `mqtt-ingest` is receiving messages, and the smoke test passes.

### Step 4: rollback (if needed)

Before the application is started again (up to step 3.7), rolling back loses nothing:

1. `docker compose stop db`;
2. revert the compose change (image `postgres:13.0-alpine`, mount `postgres_data_ams:/var/lib/postgresql/data/`);
3. `docker compose up -d`, and `docker compose --profile ingest up -d mqtt-ingest`.

The old volume was never written to.

After step 3.8, data entered on 18 would be lost by a rollback. If that becomes necessary, first dump the new data from 18 and decide what to re-enter.

### Step 5: clean up

After two weeks without problems:
- make a final backup of the 18 database;
- remove `postgres_data_ams` from both compose files and delete the volume with `docker volume rm <project>_postgres_data_ams`;
- move the dumps in `backups/` to safe storage outside the server. Don't commit them: they contain personal data.

Also decide whether to keep both compose files. The duplicate is a known issue.

## Follow-up (not part of this upgrade)

- **Pin the image by digest** as well as by tag, and track the PostgreSQL 18.x minor releases. They only need a new image, no dump and restore.
- **Schedule regular backups** with `pg_dump` 18 and test a restore. There are none in the repository now.
- **Move the database password out of the compose file and `.env.dev`** (see *Known issues* in architecture.md).
- **Upgrade Django** to a supported version. That is a separate, larger piece of work, planned in [plan-python-django-upgrade.md](plan-python-django-upgrade.md). It removes the risk of running an untested combination.

## Sources

- [PostgreSQL 14 release notes](https://www.postgresql.org/docs/release/14.0/): migration section, `password_encryption`
- [PostgreSQL 15 release notes](https://www.postgresql.org/docs/release/15.0/): permissions on schema `public`
- [PostgreSQL 18 release notes](https://www.postgresql.org/docs/release/18.0/): data checksums, md5 deprecation
- [PostgreSQL versioning policy](https://www.postgresql.org/support/versioning/): end of life of 13
- [Docker official image `postgres`](https://hub.docker.com/_/postgres): `PGDATA` and the volume in 18+
- [docker-library/postgres PR #1259](https://github.com/docker-library/postgres/pull/1259) and [issue #1370](https://github.com/docker-library/postgres/issues/1370): why the layout changed, and what breaks with the old mount
