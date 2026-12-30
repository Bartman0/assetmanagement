# MQTT test broker and TokenTap simulator

A local stand-in for Practica's MQTT broker, with simulated Tap&Track trackers that publish credible, consistent telemetry. Use it to develop and test the `mqtt-ingest` service and everything after it without touching Practica's broker. The message contract is described in [docs/architecture-iot.md](../docs/architecture-iot.md).

| Part | What it is |
|---|---|
| `mosquitto` | Eclipse Mosquitto 2.0, MQTT 5 over TLS on port 8883, client certificates from a private test CA. Set up like Practica's broker. |
| `tokentap-sim` | A Python simulator (`simulator/`) that publishes to `t/post1/prac1/d/{device-id}/{tel\|st}/{name}` with QoS 1 |

## Quick start

```sh
mqtt-sim/make-certs.sh                       # once: creates mqtt-sim/certs/ (gitignored)
docker compose --profile sim up -d mosquitto tokentap-sim
docker compose logs -f tokentap-sim          # one line per report of our own devices
```

By default 3 own and 5 foreign devices report every 15 minutes. For a busier demo:

```sh
SIM_INTERVAL=20s docker compose --profile sim up -d tokentap-sim
```

A plain `docker compose up` doesn't start either service.

## Subscribing

The `ams-reader` certificate plays our role towards Practica: it may subscribe to `t/post1/prac1/#` and may not publish. From the repo root:

```sh
mqttx sub --load-options mqtt-sim/mqttx-sim-options.json
```

That config uses a persistent session (clean start off, session expiry 3600 s), like the ingest service.

## The ingest service against this broker

`docker compose --profile sim up -d` also starts `mqtt-ingest-sim`, which runs `manage.py run_mqtt_ingest` against this broker with the `ams-reader` certificate and writes to the dev database. It needs no env file.

Every simulated device registers itself as unassigned. To store a device's readings, assign it to a scheme at `/admin/telemetry/device/?assigned=no`. Within a minute its readings appear. Our own devices are listed by `docker compose run --rm -T tokentap-sim devices`.

Don't run `mqtt-ingest-sim` together with `mqtt-ingest`, which reads from Practica's broker: both write to the same database.

Alerts (low battery, not charging, silent, moved) are checked by the Celery worker. To see them, run a worker with pushes switched off, so nothing goes to Firebase:

```sh
docker compose run -d --name ams-celery-sim --no-deps -e TELEMETRY_PUSH=false \
  -v "$PWD/backend/asset-management-tool:/asset-management-tool" \
  celery celery -A config_pannel worker -l info
```

Then start the simulator with a scenario, for example `--scenario battery_drain:device=0,start=1m,rate=6 --scenario moved:device=1,start=1m`, and watch `/admin/telemetry/alert/`.

## Certificates

`make-certs.sh` creates, with EC keys like Practica's:

- `ca.crt` / `ca.key`: the test CA (trust anchor);
- `server.crt` / `server.key`: valid for `mosquitto`, `localhost` and `127.0.0.1`;
- `sim-publisher.crt` / `.key`: the simulator, which may only publish;
- `ams-reader.crt` / `.key`: our side, which may only subscribe.

The broker uses the certificate CN as the username for the ACL in `mosquitto/acl`. The keys are throwaway and world-readable so containers can read them. Run `make-certs.sh --force` to replace them.

## What the simulator sends

Every report contains six `tel` values per device, plus `st` values after a (re)boot. The body follows the contract exactly: `{"v": 1, "ts": 0, "sid": "…", "val": …}`.

| Name | Behaviour |
|---|---|
| `bat` | Li-ion voltage, 3.3–4.2 V. Charges from the panel during the day, drains slowly at night, a little higher while charging. |
| `solar` | Panel voltage, 0 at night, up to ~6 V. Follows the sun in the schemes' time zone, with day length by season and cloudier days in the monsoon (June–September). |
| `rssi` | Signal strength in dBm, a fixed level per device (−100 to −75) with noise |
| `lat`, `lon` | A fixed point per device in the hills around Kathmandu, with a few metres of GPS jitter |
| `tach` | Cumulative dispense counter (confirmed by Practica). 80–150 tokens a day per device, with morning and evening peaks. Doesn't count while the tracker has no power. |
| `st/fw`, `st/boot` | **Placeholders** until Practica tells us which status names exist: firmware version and boot count |

Units and meanings are our working assumptions (see the questions for Practica in the architecture doc). Once the Phase 0 recording of real traffic exists, tune `tokentap_sim/physics.py` and `device.py` to match it.

Device IDs and sensor IDs are UUIDv7, like Practica's. The same seed (`--seed`, default 42) always gives the same devices and values. Adding foreign devices doesn't change the IDs of our own devices. To list them, for example to register them in Django admin:

```sh
docker compose run --rm -T tokentap-sim devices
```

## Scenarios

Switch on faults and edge cases with `--scenario NAME[:key=value,...]` (repeatable). Common keys are `device` (index of an own device, or `all`), `start` and `duration` (`90s`, `15m`, `2h`, `3d`). They never apply to foreign devices.

| Scenario | Effect | Tests |
|---|---|---|
| `battery_drain` | No charging and extra drain (`rate`, default 0.1/h). Battery goes low, then the tracker browns out and goes silent. It boots again (`st/boot`) when the scenario ends. | Low-battery alert, then silence |
| `solar_fault` | `solar` reads 0, battery runs down over about a week | Charging-problem alert |
| `silent` | No reports; dispenses still count | Silence check; volume after a gap |
| `moved` | Position jumps once by `distance` metres (default 500) | Moved-device alert |
| `counter_reset` | `tach` drops to 0 once (power loss), with `st/boot` | Reset detection in the daily rollup |
| `midnight_dispense` | Dispenses in the last minute of each day in `--tz`, reports at 23:59:50 and 00:00:10 | Day boundaries in the rollup, which uses UTC days: run with `--tz UTC` (or `SIM_TZ=UTC`) |
| `duplicate` | Message sent twice (probability `p`) | QoS 1 duplicates |
| `null_value` | `val` is `null` | Null handling |
| `unknown_version` | `v` is 2 | Dropping unknown versions |
| `malformed_topic` | Missing, extra or wrong segment, or a device ID that isn't a UUID | Dropping bad topics |
| `invalid_json` | Truncated body | Dropping invalid JSON |

Example, in the compose service:

```sh
docker compose run --rm tokentap-sim live --verbose --interval 30s --client-id sim-faults \
  --scenario battery_drain:device=1,rate=2 --scenario duplicate:device=all,p=0.2
```

Give each extra simulator run its own `--client-id`: the broker disconnects an older client with the same ID.

### Reconnect burst

The broker, not the simulator, queues messages while a persistent-session subscriber is offline (up to `max_queued_messages` in `mosquitto.conf`). To test the burst after a reconnect, stop the subscriber, wait, and start it again with the same client ID. The queued messages arrive within a second or two.

## Live mode and backfill mode

**Live** (`live`, the default) publishes in real time with `ts = 0`, like the real devices today. Our receive time is then the only time, so you can't speed up the clock. `--interval` only makes reports more frequent. Use `--ts real` to test the moment Practica starts filling `ts`, and `--dry-run` to print messages instead of publishing.

**Backfill** (`backfill`) generates history in one go, with `ts` filled in by default. Without `ts`, history has no usable time.

```sh
# 30 days to a file (JSON Lines: topic, raw payload, received_at)
mkdir -p mqtt-sim/out
docker compose run --rm -T tokentap-sim backfill --days 30 --out - > mqtt-sim/out/30d.jsonl

# or straight into the broker, for a subscriber with a persistent session
docker compose run --rm -T tokentap-sim backfill --days 3 --publish --client-id sim-backfill

# fixed end time, so the output is the same every run (for test fixtures)
docker compose run --rm -T tokentap-sim backfill --days 2 --end 2026-12-01T00:00:00+05:45 --out -
```

The JSONL lines are what a subscriber would have received, so backend tests can feed them to the parser and the ingest code without a broker. Keep the payload as raw text, because some scenarios produce invalid JSON on purpose.

## Running without Docker

```sh
cd mqtt-sim/simulator
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest                                    # simulator tests
python -m tokentap_sim live --ca ../certs/ca.crt \
  --cert ../certs/sim-publisher.crt --key ../certs/sim-publisher.key --verbose
```

## Notes on TLS and the broker

- On Python 3.15, `paho-mqtt` 2.1's `tls_set()` fails, because `ssl.PROTOCOL_TLSv1_2` no longer exists. The simulator and the ingest service build an `ssl.create_default_context(...)` and pass it to `tls_set_context()`, which works on every version and checks the hostname.
- Python 3.13 and newer verify certificates strictly and need an Authority Key Identifier. That's why `make-certs.sh` adds one. Practica's certificates may need the same check.
- Mosquitto keeps at most 1000 queued messages per offline client by default. We raised that to 200,000, because our subscription covers every Practica device. Ask Practica for their limit and use it here.
