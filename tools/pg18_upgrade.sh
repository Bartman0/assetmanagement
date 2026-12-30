#!/usr/bin/env bash
# Upgrade the compose `db` service from PostgreSQL 13 to 18 by dump and restore.
# See docs/plan-postgres-18-upgrade.md; this script runs its steps 1 and 3.1 to 3.8.
#
#   tools/pg18_upgrade.sh inventory   # step 1: facts about the running database, changes nothing
#   tools/pg18_upgrade.sh cutover     # steps 3.1 to 3.8: stop writers, dump, switch, restore, check, restart
#
# Run it from the repository root, after the compose file already points `db` at
# postgres:18 (the running container is still the old 13 one until this script
# recreates it). The old volume is never written to, so rolling back is: revert
# the compose change and `docker compose up -d db`.
#
# Environment (all optional):
#   COMPOSE_FILE    compose file to use (default: docker-compose.yml)
#   DB_USER, DB_NAME  database login and name (default: amsuser, ams)
#   PG18_IMAGE      image whose pg_dump makes the dump (default: the db image from the compose file)
#   BACKUP_DIR      where dumps and row counts go (default: backups)
set -euo pipefail

DB_USER=${DB_USER:-amsuser}
DB_NAME=${DB_NAME:-ams}
BACKUP_DIR=${BACKUP_DIR:-backups}
# Services that write to the database. Only those that are running get stopped, and they are started again at the end.
WRITERS=(mqtt-ingest mqtt-ingest-sim celery celery-beat web frontend)
NEW_VOLUME_KEY=postgres18_data_ams

dc() { docker compose "$@"; }
log() { printf '\n== %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

psql_db() { dc exec -T db psql -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 -tA "$@"; }

# Exact row count per table, the same query as step 3.7 of the plan.
COUNT_SQL="select table_name, (xpath('/row/c/text()', query_to_xml(
  format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
  from information_schema.tables
  where table_schema = 'public' and table_type = 'BASE TABLE' order by 1"

running_major() { psql_db -c "show server_version_num" | cut -c1-2; }

inventory() {
  dc ps --status running --services | grep -qx db || die "the db service isn't running"
  log "Server, size, roles, extensions, databases"
  dc exec -T db psql -U "$DB_USER" -d "$DB_NAME" \
    -c "select version()" \
    -c "select pg_size_pretty(pg_database_size('$DB_NAME')) as size" \
    -c "\du" -c "\dx" -c "\l"
  log "Compose network of db"
  docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$(dc ps -q db)"
  log "Docker volumes of this project"
  docker volume ls --filter "name=$(dc config db | sed -n 's/^name: //p')_"
}

cutover() {
  local project image target stamp dump net was_running=() svc
  project=$(dc config db | sed -n 's/^name: //p')
  image=$(dc config db | sed -n 's/^    image: //p')
  target=$(dc config db | sed -n 's/^ *target: //p' | tr '\n' ' ')
  PG18_IMAGE=${PG18_IMAGE:-$image}

  log "Preflight"
  [[ $image == postgres:18* ]] || die "compose file has db image '$image'; switch it to postgres:18 first (step 3.3)"
  [[ " $target " == *" /var/lib/postgresql "* ]] || die "compose file mounts db at '$target'; it must be /var/lib/postgresql"
  dc ps --status running --services | grep -qx db || die "the old db container isn't running"
  [[ $(running_major) == 13 ]] || die "the running db is PostgreSQL $(running_major), not 13: already upgraded?"
  if docker volume inspect "${project}_${NEW_VOLUME_KEY}" >/dev/null 2>&1; then
    die "volume ${project}_${NEW_VOLUME_KEY} already exists. If it is from a failed attempt, remove it: docker volume rm ${project}_${NEW_VOLUME_KEY}"
  fi
  net=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' "$(dc ps -q db)")
  PGPASSWORD=$(dc exec -T db printenv POSTGRES_PASSWORD)
  export PGPASSWORD
  echo "project $project, network $net, old server 13, new image $image"

  log "3.1 Stop the writers"
  for svc in "${WRITERS[@]}"; do
    if dc ps --status running --services | grep -qx "$svc"; then was_running+=("$svc"); fi
  done
  if ((${#was_running[@]})); then dc stop "${was_running[@]}"; fi
  dc ps --status running --services

  log "3.2 Dump with the 18 tools"
  mkdir -p "$BACKUP_DIR"
  stamp=$(date +%Y%m%d-%H%M%S)
  dump="ams-pg13-$stamp.dump"
  docker run --rm --network "$net" -e PGPASSWORD -v "$PWD/$BACKUP_DIR:/backups" "$PG18_IMAGE" \
    pg_dump -h db -U "$DB_USER" -d "$DB_NAME" -Fc --no-owner --no-privileges -f "/backups/$dump"
  dc exec -T db pg_dumpall -U "$DB_USER" > "$BACKUP_DIR/ams-pg13-full-$stamp.sql"
  psql_db -c "$COUNT_SQL" > "$BACKUP_DIR/counts-13-$stamp.txt"
  ls -l "$BACKUP_DIR"/*"$stamp"*

  log "3.3 Stop the old database and start PostgreSQL 18 on the new volume"
  dc stop db
  dc up -d db
  # TCP, not the socket: during its first start the image runs a temporary server that only listens on the socket.
  for _ in $(seq 1 60); do
    if dc exec -T db pg_isready -q -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME"; then break; fi
    sleep 2
  done
  dc exec -T db pg_isready -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" || die "PostgreSQL 18 didn't come up; see: docker compose logs db"
  [[ $(running_major) == 18 ]] || die "db came up as PostgreSQL $(running_major), not 18"

  log "3.4 Restore"
  dc cp "$BACKUP_DIR/$dump" db:/tmp/ams.dump
  dc exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" --no-owner --no-privileges --exit-on-error /tmp/ams.dump
  dc exec -T db rm /tmp/ams.dump

  log "3.5 Other roles: recreate by hand if the inventory listed any besides $DB_USER"

  log "3.6 Refresh the statistics"
  dc exec -T db vacuumdb -U "$DB_USER" -d "$DB_NAME" --analyze-in-stages

  log "3.7 Check"
  psql_db -c "$COUNT_SQL" > "$BACKUP_DIR/counts-18-$stamp.txt"
  if diff "$BACKUP_DIR/counts-13-$stamp.txt" "$BACKUP_DIR/counts-18-$stamp.txt"; then
    echo "row counts match ($(wc -l < "$BACKUP_DIR/counts-18-$stamp.txt" | tr -d ' ') tables)"
  else
    die "row counts differ. The application is still stopped. To roll back, see step 4 of the plan."
  fi
  psql_db -c "select version()" -c "show password_encryption" -c "show data_checksums"
  dc run --rm --no-deps web python manage.py migrate --plan

  log "3.8 Start what was running before"
  if ((${#was_running[@]})); then
    dc up -d --no-deps "${was_running[@]}"
    # Beat used to run inside the celery container (run_ams.sh: worker -B --detach), and stopping celery
    # ended it. It is its own service now: start that, and never a second beat with -B.
    if printf '%s\n' "${was_running[@]}" | grep -qx celery && ! printf '%s\n' "${was_running[@]}" | grep -qx celery-beat; then
      dc up -d --no-deps celery-beat
    fi
  fi
  dc ps
  cat <<EOF

Done. PostgreSQL 18 runs on volume ${project}_${NEW_VOLUME_KEY}; the old data is untouched in ${project}_postgres_data_ams.
Smoke test now (plan, step 3.8). Dumps and row counts are in $BACKUP_DIR/: keep them out of git.
EOF
}

case "${1:-}" in
  inventory) inventory ;;
  cutover) cutover ;;
  *) sed -n '2,7p' "$0"; exit 2 ;;
esac
