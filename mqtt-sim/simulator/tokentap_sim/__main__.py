"""TokenTap telemetry simulator.

    python -m tokentap_sim live       publish in real time to an MQTT broker
    python -m tokentap_sim backfill   generate history (to a JSONL file or the broker)
    python -m tokentap_sim devices    print the simulated devices as JSON

Run with --help on a subcommand for its options.
"""

import argparse
import json
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone

from . import scenarios as scen
from .sim import InstantClock, RealClock, Simulation
from .sinks import JsonlSink, MqttSink, StdoutSink

log = logging.getLogger("tokentap_sim")


def _env(name, default=None):
    return os.environ.get(name, default)


def _common(parser):
    parser.add_argument("--seed", type=int, default=int(_env("SIM_SEED", 42)),
                        help="random seed; the same seed gives the same devices and values (default 42)")
    parser.add_argument("--own", type=int, default=int(_env("SIM_OWN", 3)),
                        help="devices on our schemes (default 3)")
    parser.add_argument("--foreign", type=int, default=int(_env("SIM_FOREIGN", 5)),
                        help="other Practica devices we should ignore (default 5)")
    parser.add_argument("--interval", type=scen.parse_duration, default=_env("SIM_INTERVAL", "15m"),
                        help="time between reports per device, e.g. 10s, 15m (default 15m)")
    parser.add_argument("--tz", default=_env("SIM_TZ", "Asia/Kathmandu"),
                        help="time zone of the schemes (default Asia/Kathmandu)")
    parser.add_argument("--scenario", action="append", type=scen.parse_scenario, default=[],
                        metavar="NAME[:key=value,...]", help="switch on a scenario; repeatable (see list below)")
    parser.add_argument("-v", "--verbose", action="store_true", help="log every report of our own devices")


def _broker(parser):
    parser.add_argument("--host", default=_env("MQTT_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(_env("MQTT_PORT", 8883)))
    parser.add_argument("--client-id", default=_env("MQTT_CLIENT_ID", "tokentap-sim"))
    parser.add_argument("--ca", default=_env("MQTT_CA_CERT", "certs/ca.crt"))
    parser.add_argument("--cert", default=_env("MQTT_CLIENT_CERT", "certs/sim-publisher.crt"))
    parser.add_argument("--key", default=_env("MQTT_CLIENT_KEY", "certs/sim-publisher.key"))


def build_parser():
    epilog = "scenarios:\n" + scen.describe() + "\n\n" + scen.__doc__.split("\n\n", 1)[1]
    fmt = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(prog="tokentap_sim", description=__doc__, formatter_class=fmt)
    sub = parser.add_subparsers(dest="command", required=True)

    live = sub.add_parser("live", help="publish in real time", epilog=epilog, formatter_class=fmt)
    _common(live)
    _broker(live)
    live.add_argument("--ts", choices=["zero", "real"], default=_env("SIM_TS", "zero"),
                      help="ts in the body: 0 like the real devices today, or the real time (default zero)")
    live.add_argument("--dry-run", action="store_true", help="print messages instead of publishing")

    backfill = sub.add_parser("backfill", help="generate history", epilog=epilog, formatter_class=fmt)
    _common(backfill)
    _broker(backfill)
    backfill.add_argument("--days", type=float, default=7, help="days of history (default 7)")
    backfill.add_argument("--end", help="end of the history, ISO 8601 (default: now)")
    backfill.add_argument("--ts", choices=["zero", "real"], default="real",
                          help="ts in the body (default real: with ts=0 history has no usable time)")
    target = backfill.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", help="write JSONL to this file ('-' for stdout)")
    target.add_argument("--publish", action="store_true", help="publish to the broker as fast as possible")

    devices = sub.add_parser("devices", help="print the simulated devices as JSON")
    _common(devices)
    return parser


def _reporter(verbose):
    def on_report(device, t, values):
        if not (verbose and device.own):
            return
        local = datetime.fromtimestamp(t, device.tz).strftime("%Y-%m-%d %H:%M:%S %Z")
        shown = " ".join(f"{name}={val}" for _, name, val in values if name not in ("lat", "lon"))
        log.info("%s  %-28s %s", local, device.label, shown)
    return on_report


def _make_sim(args):
    return Simulation(seed=args.seed, own=args.own, foreign=args.foreign, interval=args.interval,
                      tz=args.tz, ts_mode=getattr(args, "ts", "zero"), scenarios=args.scenario)


def _mqtt_sink(args):
    return MqttSink(host=args.host, port=args.port, client_id=args.client_id,
                    ca=args.ca, cert=args.cert, key=args.key)


def cmd_devices(args):
    sim = _make_sim(args)
    json.dump([d.manifest() for d in sim.devices], sys.stdout, indent=2)
    print()


def cmd_live(args):
    sim = _make_sim(args)
    sink = StdoutSink() if args.dry_run else _mqtt_sink(args)
    log.info("live: %d own + %d foreign devices, every %ss, ts=%s, scenarios: %s", args.own, args.foreign,
             f"{args.interval:g}", args.ts, ", ".join(s.name for s in args.scenario) or "none")
    for device in sim.own_devices:
        log.info("  %s  %s", device.device_id, device.label)
    try:
        # First reports within 5 s of starting, then every interval.
        sim.run(RealClock(), sink, start=time.time(), stagger=min(5.0, args.interval),
                on_report=_reporter(args.verbose))
    finally:
        sink.close()


def cmd_backfill(args):
    end = datetime.fromisoformat(args.end).timestamp() if args.end else time.time()
    end -= end % args.interval
    start = end - args.days * 86400
    sim = _make_sim(args)
    if args.publish:
        sink = _mqtt_sink(args)
    else:
        stream = sys.stdout if args.out == "-" else open(args.out, "w", encoding="utf-8")
        sink = JsonlSink(stream, args.seed)
    try:
        sent = sim.run(InstantClock(start), sink, start=start, until=end, on_report=_reporter(args.verbose))
    finally:
        sink.close()
        if args.out and args.out != "-":
            sink.stream.close()
    fmt = lambda ts: datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")
    log.info("backfill: %d messages from %s to %s", sent, fmt(start), fmt(end))


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    # docker stop sends SIGTERM: exit cleanly so the MQTT session is closed.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    args = build_parser().parse_args(argv)
    try:
        {"devices": cmd_devices, "live": cmd_live, "backfill": cmd_backfill}[args.command](args)
    except (ValueError, ConnectionError) as exc:
        log.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
