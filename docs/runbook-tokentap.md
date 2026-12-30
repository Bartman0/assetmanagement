# Runbook: TokenTap telemetry

How to keep the TokenTap telemetry running, and what to do when it isn't. Written on 2026-12-31 with phase 8 of [plan-mqtt-ingestion.md](plan-mqtt-ingestion.md); the design is in [architecture-iot.md](architecture-iot.md).

All commands run from the repository root on the server. In the examples, `dc` means `docker compose`, and `dc --profile ingest` is needed for the `mqtt-ingest` service.

## What runs

| What | Where | When | Does |
|---|---|---|---|
| `mqtt-ingest` | compose service, profile `ingest` | always; **exactly one instance** | Receives the messages from Practica's broker and stores them. Logs a heartbeat line every minute. Checks its client certificate at start and daily. |
| `celery` | compose service | always | Runs the tasks below. |
| `celery-beat` | compose service | always; **exactly one instance** | Starts the scheduled tasks below. Two beats send every task, and every reminder, twice. |
| `telemetry.process_reading` | Celery task | for every stored reading | Opens and resolves alerts for that tap. |
| `telemetry.silence_check` | scheduled | every 15 minutes | Opens "silent" for taps without messages for 6 hours. Skipped when no tap at all was heard for 30 minutes, because then the problem is ours. |
| `telemetry.daily_rollup` | scheduled | hourly | Recalculates today's and yesterday's litres per tap, and the supply records of opted-in schemes. |
| `telemetry.ingest_health` | scheduled | every 5 minutes | Mails the operators when no message arrived from any tap for 60 minutes, and again when messages are back. |
| `telemetry.retention` | scheduled | daily at 02:30 UTC | Deletes raw readings received more than 13 months ago. Daily totals, latest values and alerts are kept. |

The scheduled tasks are rows in `django_celery_beat` (admin: *Periodic tasks*), created by the telemetry migrations. Changes made there, such as a different time, are kept.

## How you find out something is wrong

1. **Mail to the operators** (`TELEMETRY_OPS_EMAILS`):
   - "no TokenTap messages": nothing from any tap for 60 minutes. See *No messages*.
   - "TokenTap messages again": the outage is over. It says how long the gap was. See *After an outage*.
   - "MQTT client certificate": it expires within 30 days, or has expired. See *Rotating the client certificate*.
2. **The health endpoint**, `GET /api/v1/telemetry/health/`, without login. Point an uptime monitor at it.
   - **200** `{"status": "ok", ...}`: all good. `"no_data"` means no tap has ever reported.
   - **503** `{"status": "down", ...}`: `"ingest": "down"` means no messages for 60 minutes; `"scheduler": "stale"` means Celery beat stopped.
   - **Use it even if mail works.** When beat stops, the mail can't come, because beat starts the task that sends it. Only this endpoint notices.
3. **The heartbeat line** in the `mqtt-ingest` log, every minute:

   ```
   heartbeat last 60 s: received 12, stored 10, rejected 1 (duplicate 1, rejected:bad_json 1)
   ```

   - **`received 0`** for a long time: nothing comes in. See *No messages*.
   - **Many `rejected`:** the message format changed, or a device sends nonsense. The reason is in the brackets, and every rejection is logged with its payload. Tell Practica.
   - **`unassigned`/`new_device`:** messages from taps that aren't linked to a scheme. See *Adding a device*.
4. **Scheme users** get "silent", "low battery", "not charging" and "moved" alerts for their own taps in the Android app. Those are about one tap, not about the system.

Without `TELEMETRY_OPS_EMAILS`, or when sending fails, the mails are only logged, as errors from `telemetry.ops` in the `celery` log (or the `mqtt-ingest` log for the certificate). Mail is configured with `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` and `DEFAULT_FROM_EMAIL` in the server's env file; see the commented lines in `backend/asset-management-tool/.env.dev`.

## No messages

**Time matters.** The broker keeps our messages for one hour (`MQTT_SESSION_EXPIRY`, 3600 s) after the connection drops. Within that hour nothing is lost: after reconnecting, the broker delivers the queue. After that hour it drops what it queued. The mail comes after 60 minutes without messages, so act on it straight away.

1. **Is the service running?**

   ```
   dc --profile ingest ps mqtt-ingest
   dc --profile ingest logs --tail 200 mqtt-ingest
   ```

   It restarts by itself (`restart: always`). A service that keeps restarting shows up as `Restarting` with a short uptime.
2. **What does the log say?**

   | Log line | Meaning | Do |
   |---|---|---|
   | `could not connect to <host>:<port> (TLS, DNS or network); retrying`, and heartbeats ending in `NOT CONNECTED to the broker` | The connection fails before MQTT starts. Most often a certificate problem: ours expired or was revoked, the broker's doesn't match `MQTT_CA_CERT`, or a file is missing. Otherwise DNS or a firewall. | Check our certificate's expiry (see *Rotating the client certificate*) and the files in `./mqtt` (or `MQTT_CERT_DIR`) against the paths in `.env.mqtt`. Then see the TLS error itself with the command below the table. |
   | `broker refused the connection: Not authorized` (or similar) | TLS works, but the broker doesn't accept us, e.g. our client ID | Ask Practica. |
   | `could not read the client certificate` | The certificate file is missing or not a PEM file | Check the files and paths as above. |
   | `database unreachable; stopping without acknowledging` | Postgres is down. The service exits, and compose restarts it. Nothing is lost: the broker delivers the unacknowledged messages again. | Fix the database (`dc ps db`, `dc logs db`). |
   | `disconnected (Session taken over); reconnecting`, again and again | A second instance with the same client ID is running somewhere; the two keep throwing each other out | Find and stop the other one. Only one `mqtt-ingest` may run, across all servers. |
   | `subscription to t/post1/prac1/# refused` | The broker doesn't allow our topic | Ask Practica. |
   | connected and subscribed, but `received 0` | The connection works, but nothing is sent to us | Ask Practica whether their broker and the taps are up. |

   To see the TLS error itself, connect by hand from the server, using the host and port from `.env.mqtt`:

   ```
   openssl s_client -connect <host>:<port> -CAfile mqtt/<CA file> \
     -cert mqtt/<client certificate file> -key mqtt/<client key file> </dev/null
   ```

   `Verify return code: 0 (ok)` means our side of TLS is fine. An alert such as `certificate expired` or `unknown ca` names the problem.

3. **Restart it** once the cause is fixed:

   ```
   dc --profile ingest up -d --force-recreate mqtt-ingest
   ```

   A restart takes seconds. The service connects with the same client ID and resumes the session, so the broker delivers what it queued. The log shows `resumed session: queued messages follow`, and those readings are marked `delayed`.
4. **Check** that the heartbeat shows `stored` again and that the health endpoint returns 200. The "messages again" mail follows within 5 minutes.

## After an outage

The "messages again" mail says how long the gap was.

**Gap shorter than an hour:** nothing is lost. The queued messages arrived marked `delayed`. They count in the daily totals, but they don't open alerts, because they describe the past.

**Gap longer than an hour:** the messages from the gap are lost, but the volume is not:
- **The volume is kept.** The tap counter (`tach`) is a running total, so the first reading after the gap still includes everything dispensed during it.
- **That volume lands on the wrong day.** It is all counted on the day of that first reading, and that day is marked not complete. Days without any reading get no daily total.
- **The apps show it.** The Android app and the web dashboard show incomplete days as hatched bars.
- **Supply records.** For schemes that take their supply from TokenTap (`supply_from_telemetry`), the day after the gap has a telemetry supply record that holds the whole gap. The days in the gap have no record, so the scheme can enter those by hand if it knows better numbers. A telemetry record can't be changed by hand, but it can be deleted in the web dashboard and then entered by hand.
- **Tell the scheme.** If the gap covered whole days, tell the scheme which days are affected.

**Celery or beat was down too.** The hourly rollup only recalculates today and yesterday. If Celery or beat was down for longer, recalculate the missed days once both run again:

```
dc exec celery python manage.py telemetry_rollup --days 10
```

Use the number of days since the outage began, counting today. Recalculating complete days gives the same result, and supply records entered by hand are never overwritten.

## Rotating the client certificate

Our client certificate (`MQTT_CLIENT_CERT` and `MQTT_CLIENT_KEY` in `.env.mqtt`) comes from Practica. The service checks it at start and daily, and mails 30 days before it expires.

1. **Check the expiry date:**

   ```
   openssl x509 -enddate -noout -in mqtt/<client certificate file>
   ```

   The service also logs `client certificate valid until ...` at every start.
2. **Ask Practica for a new certificate.** If they want a certificate signing request, make a new key and request on the server, so the key never leaves it:

   ```
   openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
     -keyout mqtt/<new key file> -out mqtt/<new request file>.csr -subj "/CN=<client ID>"
   ```

   Then send them only the `.csr`. If they send a new CA certificate too, it replaces the file in `MQTT_CA_CERT`.
3. **Put the new files in `./mqtt`** (or `MQTT_CERT_DIR`) next to the old ones, readable only by the owner (`chmod 600` for the key), and point `.env.mqtt` at them. Keep the old files until the new ones work.
4. **Restart:** `dc --profile ingest up -d --force-recreate mqtt-ingest`. The restart takes seconds, well within the one-hour session, so nothing is lost.
5. **Check the log** for `connected to ... (resumed session ...)` and `client certificate valid until <new date>`. Then remove the old key and certificate.

Never commit these files or the broker's host and port: the repository is public. `./mqtt` and `.env.mqtt` are ignored by git.

## Adding a device

New taps add themselves: the first message from an unknown device ID creates a device without a scheme. Its readings are not stored until it is assigned.

1. In the admin, open *Telemetry › Devices* and filter on *assigned: no*. The device ID is the UUID from the MQTT topic; Practica can tell which tap it is.
2. Set:
   - **Water scheme:** the scheme the tap belongs to.
   - **Label:** the name users see, e.g. "Tap at school".
   - **Litres per token:** default 20. Check it with Practica for this tap.
   - **Home latitude/longitude:** where it is installed. The "moved" alert compares against this. Leave it empty to use the first position the tap reports.
   - **Active:** on.
3. The ingest service picks the change up within a minute; there's no need to restart. From then on its readings are stored, it appears in the Taps tab and page, and it counts in the daily totals.
4. **Supply from TokenTap.** Should the scheme's daily supply come from its taps instead of being typed in? Then switch on *supply from telemetry* on the scheme (admin: *Water schemes*). Do this only when all of the scheme's taps report, because the supply record is the sum of the taps that do.

**Removing a tap:** switch *Active* off. Its history stays; new messages only update *last seen*. A tap moved to another scheme keeps its history under the new scheme, so make a note of the date.

## Retention

Raw readings are deleted 13 calendar months after they arrived (`telemetry.retention`, daily at 02:30 UTC, in batches of 10,000). That keeps a full year plus a month to compare with. Daily totals per tap (`DailyUsage`), latest values, alerts and supply records are not deleted.

Change the period with `TELEMETRY_OPS['RETENTION_MONTHS']` in `settings.py`. The task logs `retention: N reading(s) received before <date> deleted`.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `TELEMETRY_OPS['INGEST_DOWN_MINUTES']` | 60 | No message from any tap for this long: mail, and the health endpoint returns 503 |
| `TELEMETRY_OPS['RETENTION_MONTHS']` | 13 | Age of raw readings that are deleted |
| `TELEMETRY_OPS['CERT_WARN_DAYS']` | 30 | Mail when the client certificate expires within this many days |
| `TELEMETRY_OPS['SCHEDULER_STALE_MINUTES']` | 15 | The health task didn't run for this long: the health endpoint reports `"scheduler": "stale"` |
| `TELEMETRY_OPS_EMAILS` (env) | empty | Who gets the mails, comma-separated |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` (env) | Django's defaults | Outgoing mail server |
| `MQTT_SESSION_EXPIRY` (env, `.env.mqtt`) | 3600 | How long the broker keeps our session and queue |
| `TELEMETRY_ALERTS` | see `settings.py` | The tap alerts for scheme users (phase 3) |
