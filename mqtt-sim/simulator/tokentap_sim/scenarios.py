"""Scenarios: faults and edge cases switched on per device.

Syntax on the command line (repeatable):

    --scenario NAME[:key=value,...]

Common keys:
    device    index of one of our own devices (0-based), or "all"; default 0
    start     offset from the start of the run, e.g. 90s, 15m, 2h, 3d; default 0
    duration  how long it lasts; default until the end of the run

Example: --scenario battery_drain:device=1,start=10m,rate=0.2
"""

import re
from dataclasses import dataclass, field

# name -> (description, default parameters)
SCENARIOS = {
    "battery_drain": ("Battery fault: no charging and extra drain (rate = charge lost per hour). "
                      "The tracker browns out and goes silent when empty.", {"rate": 0.1}),
    "solar_fault": ("Panel delivers nothing: solar reads 0, battery slowly runs down.", {}),
    "silent": ("Device stops reporting; dispenses still count up meanwhile.", {}),
    "moved": ("Device position jumps once by `distance` metres at the start time.", {"distance": 500.0}),
    "counter_reset": ("tach drops to 0 once at the start time (power loss), with st/boot.", {}),
    "midnight_dispense": ("Each local day ends with `count` dispenses and reports at 23:59:50 and 00:00:10.",
                          {"count": 3}),
    "duplicate": ("Each message is sent twice with probability p (QoS 1 redelivery).", {"p": 0.05}),
    "null_value": ("val is null with probability p.", {"p": 0.05}),
    "unknown_version": ("v is 2 with probability p.", {"p": 0.05}),
    "malformed_topic": ("Topic has a missing, extra or wrong segment with probability p.", {"p": 0.05}),
    "invalid_json": ("Body is truncated JSON with probability p.", {"p": 0.05}),
}

ONE_SHOT = {"moved", "counter_reset"}

_DURATION = re.compile(r"^(\d+(?:\.\d+)?)([smhd]?)$")
_UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(text: str) -> float:
    """'90s', '15m', '2h', '3d' or plain seconds -> seconds."""
    match = _DURATION.match(text.strip())
    if not match:
        raise ValueError(f"not a duration: {text!r} (use e.g. 90s, 15m, 2h, 3d)")
    return float(match.group(1)) * _UNITS[match.group(2)]


@dataclass
class Scenario:
    name: str
    device: int | None = 0  # None means all of our own devices
    start: float = 0.0  # seconds after the start of the run
    duration: float | None = None
    params: dict = field(default_factory=dict)

    def param(self, key):
        return self.params.get(key, SCENARIOS[self.name][1][key])

    def window(self, run_start: float) -> tuple[float, float]:
        begin = run_start + self.start
        end = begin + self.duration if self.duration is not None else float("inf")
        return begin, end

    def applies_to(self, own_index: int) -> bool:
        return self.device is None or self.device == own_index


def parse_scenario(text: str) -> Scenario:
    name, _, rest = text.partition(":")
    name = name.strip()
    if name not in SCENARIOS:
        raise ValueError(f"unknown scenario {name!r}; choose from {', '.join(SCENARIOS)}")
    scenario = Scenario(name=name)
    defaults = SCENARIOS[name][1]
    for item in filter(None, (part.strip() for part in rest.split(","))):
        key, sep, value = item.partition("=")
        if not sep:
            raise ValueError(f"expected key=value in scenario {text!r}, got {item!r}")
        key, value = key.strip(), value.strip()
        if key == "device":
            scenario.device = None if value == "all" else int(value)
        elif key == "start":
            scenario.start = parse_duration(value)
        elif key == "duration":
            scenario.duration = parse_duration(value)
        elif key in defaults:
            scenario.params[key] = type(defaults[key])(value)
        else:
            allowed = ["device", "start", "duration", *defaults]
            raise ValueError(f"scenario {name!r} has no parameter {key!r}; allowed: {', '.join(allowed)}")
    return scenario


def describe() -> str:
    lines = []
    for name, (text, defaults) in SCENARIOS.items():
        extra = ", ".join(f"{k}={v}" for k, v in defaults.items())
        lines.append(f"  {name:<18} {text}" + (f" [{extra}]" if extra else ""))
    return "\n".join(lines)
