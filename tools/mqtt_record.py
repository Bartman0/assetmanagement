# /// script
# requires-python = ">=3.9"
# dependencies = ["paho-mqtt==2.1.0"]
# ///
"""Record MQTT traffic to JSON Lines and summarise a recording.

Phase 0 of docs/plan-mqtt-ingestion.md: capture real TokenTap traffic so we
learn which names and status values occur, how often, whether `tach` only
goes up and how `sid` relates to the device and name.

    uv run tools/mqtt_record.py record --options mqttx-cli-options.json --duration 24h
    uv run tools/mqtt_record.py summarize mqtt/recordings/<file>.jsonl

`record` reads the connection from an MQTTX CLI options file (the `sub`
section, falling back to `conn`). It connects with a clean session and its
own client ID (`<clientId>-rec` unless --client-id is given), so it never
takes over a persistent session used by MQTTX or the ingest service.

Every line in the output is one JSON object: either a message, stamped with
the time we received it, or a connect/disconnect event. Recordings contain
real device IDs; keep them under mqtt/ (gitignored) and only commit the
aggregated summary.
"""

import argparse
import json
import re
import signal
import ssl
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

TOPIC_RE = re.compile(r"^t/post1/prac1/d/(?P<device>[^/]+)/(?P<kind>tel|st)/(?P<name>[^/]+)$")


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_duration(text):
    match = re.fullmatch(r"(\d+)([smhd])", text)
    if not match:
        raise argparse.ArgumentTypeError("use e.g. 90s, 15m, 2h or 1d")
    return int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]


# ---------- record ----------

def load_options(path):
    data = json.loads(Path(path).read_text())
    opts = dict(data.get("conn", {}))
    opts.update(data.get("sub", {}))
    return opts


def record(args):
    import paho.mqtt.client as mqtt

    opts = load_options(args.options)
    client_id = args.client_id or f"{opts.get('clientId', 'mqtt-record')}-rec"
    topics = args.topic or opts.get("topic") or ["t/post1/prac1/#"]
    out_path = Path(args.out or f"mqtt/recordings/{datetime.now(timezone.utc):%Y%m%dT%H%MZ}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out = out_path.open("a", encoding="utf-8")

    def write(obj):
        out.write(json.dumps(obj, separators=(",", ":")) + "\n")
        out.flush()

    counts = Counter()

    def on_connect(client, userdata, flags, reason_code, properties):
        write({"event": "connect", "at": utc_now_iso(), "reason_code": str(reason_code),
               "session_present": bool(flags.session_present)})
        print(f"{utc_now_iso()} connect: {reason_code}", file=sys.stderr)
        if not reason_code.is_failure:
            client.subscribe([(t, 1) for t in topics])

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        codes = [str(rc) for rc in reason_codes]
        write({"event": "subscribe", "at": utc_now_iso(), "reason_codes": codes})
        print(f"{utc_now_iso()} subscribe: {', '.join(codes)}", file=sys.stderr)

    def on_disconnect(client, userdata, flags, reason_code, properties):
        write({"event": "disconnect", "at": utc_now_iso(), "reason_code": str(reason_code)})
        print(f"{utc_now_iso()} disconnect: {reason_code}", file=sys.stderr)

    def on_message(client, userdata, msg):
        received_at = utc_now_iso()  # first, before anything else
        write({"received_at": received_at, "topic": msg.topic,
               "payload": msg.payload.decode("utf-8", errors="replace"),
               "qos": msg.qos, "dup": bool(msg.dup), "retain": bool(msg.retain), "mid": msg.mid})
        counts["messages"] += 1

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv5)
    client.tls_set(ca_certs=opts.get("ca"), certfile=opts.get("cert"), keyfile=opts.get("key"),
                   tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=60)

    client.connect(opts["hostname"], int(opts["port"]), keepalive=int(opts.get("keepalive", 30)),
                   clean_start=True)
    print(f"recording to {out_path} as client {client_id}", file=sys.stderr)

    stop = {"now": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    deadline = time.monotonic() + args.duration if args.duration else None
    last_report = time.monotonic()

    client.loop_start()
    try:
        while not stop["now"] and (deadline is None or time.monotonic() < deadline):
            time.sleep(1)
            if time.monotonic() - last_report >= 900:
                print(f"{utc_now_iso()} {counts['messages']} messages so far", file=sys.stderr)
                last_report = time.monotonic()
    finally:
        client.disconnect()
        client.loop_stop()
        out.close()
    print(f"done: {counts['messages']} messages in {out_path}", file=sys.stderr)


# ---------- summarize ----------

def summarize(args):
    messages, events, bad_lines = [], [], 0
    with open(args.file, encoding="utf-8") as fh:
        for line in fh:
            try:
                obj = json.loads(line)
            except ValueError:
                bad_lines += 1
                continue
            (events if "event" in obj else messages).append(obj)

    if not messages:
        print("No messages in recording.")
        return

    malformed_topic, bad_json = Counter(), 0
    rows = []  # (received_at, device, kind, name, body)
    for m in messages:
        match = TOPIC_RE.match(m["topic"])
        if not match:
            malformed_topic[m["topic"].rsplit("/", 1)[0]] += 1
            continue
        try:
            body = json.loads(m["payload"])
        except ValueError:
            bad_json += 1
            continue
        at = datetime.fromisoformat(m["received_at"].replace("Z", "+00:00"))
        rows.append((at, match["device"], match["kind"], match["name"], body, m))

    first, last = rows[0][0], rows[-1][0]
    devices = {r[1] for r in rows}
    print(f"# Recording summary: {Path(args.file).name}\n")
    print(f"- Span: {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} UTC ({(last - first).total_seconds() / 3600:.1f} h)")
    print(f"- Messages: {len(messages)} ({len(rows)} valid, {sum(malformed_topic.values())} malformed topic, {bad_json} invalid JSON, {bad_lines} unreadable lines)")
    print(f"- Devices: {len(devices)}")
    print(f"- Connects: {sum(1 for e in events if e['event'] == 'connect')}, disconnects: {sum(1 for e in events if e['event'] == 'disconnect')}")
    print(f"- QoS 1 redeliveries (dup flag): {sum(1 for r in rows if r[5].get('dup'))}; retained: {sum(1 for r in rows if r[5].get('retain'))}")

    # Body fields
    versions = Counter(r[4].get("v") for r in rows)
    ts_values = [r[4].get("ts") for r in rows]
    ts_zero = sum(1 for t in ts_values if t in (0, None))
    extra_keys = Counter(k for r in rows for k in r[4] if k not in ("v", "ts", "sid", "val"))
    print(f"- `v`: {dict(versions)}")
    print(f"- `ts`: {ts_zero} of {len(ts_values)} are 0 or missing" + (
        f"; others range {min(t for t in ts_values if t)} to {max(t for t in ts_values if t)}" if ts_zero < len(ts_values) else ""))
    if extra_keys:
        print(f"- Unexpected body keys: {dict(extra_keys)}")

    # Per name
    by_name = defaultdict(list)
    for r in rows:
        by_name[(r[2], r[3])].append(r)
    print("\n## Names\n")
    print("| type/name | messages | devices | val min | val max | null | median interval | distinct values |")
    print("|---|---|---|---|---|---|---|---|")
    for (kind, name), items in sorted(by_name.items()):
        vals = [r[4].get("val") for r in items]
        nums = [v for v in vals if isinstance(v, (int, float))]
        per_device = defaultdict(list)
        for r in items:
            per_device[r[1]].append(r[0])
        gaps = [(b - a).total_seconds() for times in per_device.values() for a, b in zip(times, times[1:])]
        distinct = Counter(json.dumps(v) for v in vals)
        distinct_txt = ", ".join(f"{k}×{c}" for k, c in distinct.most_common(5)) if len(distinct) <= 10 else f"{len(distinct)} values"
        print(f"| {kind}/{name} | {len(items)} | {len(per_device)} | {min(nums) if nums else '-'} | {max(nums) if nums else '-'} "
              f"| {sum(1 for v in vals if v is None)} | {format_seconds(statistics.median(gaps)) if gaps else '-'} | {distinct_txt} |")

    # sid
    sids_per_device_name = defaultdict(set)
    names_per_sid = defaultdict(set)
    for r in rows:
        sid = r[4].get("sid")
        sids_per_device_name[(r[1], r[2], r[3])].add(sid)
        names_per_sid[sid].add((r[1], r[2], r[3]))
    multi_sid = sum(1 for s in sids_per_device_name.values() if len(s) > 1)
    shared_sid = sum(1 for s in names_per_sid.values() if len(s) > 1)
    print("\n## Sensor IDs\n")
    print(f"- (device, name) pairs with more than one `sid`: {multi_sid} of {len(sids_per_device_name)}")
    print(f"- `sid`s used for more than one (device, name): {shared_sid} of {len(names_per_sid)}")

    # tach
    tach = defaultdict(list)
    for r in rows:
        if r[3] == "tach" and isinstance(r[4].get("val"), (int, float)):
            tach[r[1]].append(r[4]["val"])
    if tach:
        decreases = {d: sum(1 for a, b in zip(v, v[1:]) if b < a) for d, v in tach.items()}
        steps = [b - a for v in tach.values() for a, b in zip(v, v[1:]) if b >= a]
        print("\n## tach\n")
        print(f"- Devices reporting tach: {len(tach)}; devices where it ever went down: {sum(1 for c in decreases.values() if c)}")
        print(f"- Increase over the recording per device: min {min(v[-1] - v[0] for v in tach.values())}, "
              f"max {max(v[-1] - v[0] for v in tach.values())}")
        if steps:
            print(f"- Step between consecutive messages: median {statistics.median(steps)}, max {max(steps)}, "
                  f"zero steps {sum(1 for s in steps if s == 0)} of {len(steps)}")

    # Exact repeats (possible duplicates without dup flag)
    seen, repeats = {}, 0
    for r in rows:
        key = (r[5]["topic"], r[5]["payload"])
        if key in seen and (r[0] - seen[key]).total_seconds() <= 60:
            repeats += 1
        seen[key] = r[0]
    print(f"\n- Identical topic+payload repeated within 60 s: {repeats}")
    if malformed_topic:
        print(f"- Malformed topic prefixes: {dict(malformed_topic.most_common(5))}")


def format_seconds(seconds):
    if seconds < 120:
        return f"{seconds:.0f} s"
    if seconds < 7200:
        return f"{seconds / 60:.1f} min"
    return f"{seconds / 3600:.1f} h"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="subscribe and write messages to JSON Lines")
    rec.add_argument("--options", default="mqttx-cli-options.json", help="MQTTX CLI options file")
    rec.add_argument("--client-id", help="default: <clientId from options>-rec")
    rec.add_argument("--topic", action="append", help="default: topic from options")
    rec.add_argument("--duration", type=parse_duration, help="stop after e.g. 24h; default: until Ctrl-C")
    rec.add_argument("--out", help="default: mqtt/recordings/<UTC start>.jsonl")
    rec.set_defaults(func=record)

    summ = sub.add_parser("summarize", help="print a Markdown summary of a recording")
    summ.add_argument("file")
    summ.set_defaults(func=summarize)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
