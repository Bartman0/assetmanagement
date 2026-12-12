"""One simulated Tap&Track tracker: its fixed identity and its changing state."""

import json
import math
import random
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from . import physics
from .scenarios import ONE_SHOT, Scenario

TOPIC_PREFIX = "t/post1/prac1"
TEL_NAMES = ("bat", "solar", "rssi", "lat", "lon", "tach")
# Placeholders until Practica tells us which status names exist.
ST_NAMES = ("fw", "boot")
FIRMWARE = "1.4.2"
LITRES_PER_TOKEN = 20

# Rural water schemes in Nepal's hills around the Kathmandu valley.
SITES = [
    ("Kavrepalanchok", 27.630, 85.550),
    ("Sindhupalchok", 27.950, 85.690),
    ("Nuwakot", 27.920, 85.160),
    ("Dhading", 27.870, 84.900),
    ("Makwanpur", 27.430, 85.030),
    ("Dolakha", 27.670, 86.070),
    ("Gorkha", 28.000, 84.630),
    ("Lalitpur", 27.500, 85.330),
]

# 2026-02-01T00:00:00Z: device IDs carry a UUIDv7 creation time after this.
_FIRST_DEVICE_MS = 1_769_904_000_000
_METRES_PER_DEGREE = 111_320


def uuid7(rng: random.Random, unix_ms: int) -> str:
    """A UUIDv7 (time-ordered, like Practica's IDs) built from a seeded random stream."""
    value = (unix_ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76 | rng.getrandbits(12) << 64
    value |= 0b10 << 62 | rng.getrandbits(62)
    return str(uuid.UUID(int=value))


@dataclass
class Message:
    topic: str
    payload: str  # raw text: may deliberately be invalid JSON


@dataclass
class Device:
    seed: int
    own: bool
    index: int
    tz: ZoneInfo
    device_id: str = ""
    label: str = ""
    site: str = ""
    home_lat: float = 0.0
    home_lon: float = 0.0
    sids: dict = field(default_factory=dict)
    tokens_per_day: float = 0.0
    rssi_base: float = 0.0
    phase: float = 0.0  # 0..1, where in the reporting interval this device reports
    scenarios: list = field(default_factory=list)  # (Scenario, begin, end)

    @classmethod
    def create(cls, seed: int, own: bool, index: int, tz: ZoneInfo) -> "Device":
        kind = "own" if own else "foreign"
        rng = random.Random(f"{seed}:{kind}:{index}")
        created_ms = _FIRST_DEVICE_MS + rng.randrange(60 * 86_400_000)
        device = cls(seed=seed, own=own, index=index, tz=tz)
        device.device_id = uuid7(rng, created_ms)
        device.sids = {name: uuid7(rng, created_ms + rng.randrange(600_000)) for name in TEL_NAMES + ST_NAMES}
        if own:
            site, lat, lon = SITES[index % len(SITES)]
            spread = 0.02
            device.label = f"Tap {index + 1} ({site})"
        else:
            site, lat, lon = rng.choice(SITES)
            spread = 0.3
            device.label = f"Foreign device {index + 1}"
        device.site = site
        device.home_lat = round(lat + rng.uniform(-spread, spread), 6)
        device.home_lon = round(lon + rng.uniform(-spread, spread), 6)
        device.tokens_per_day = rng.uniform(80, 150)
        device.rssi_base = rng.uniform(-100, -75)
        device.phase = rng.random()
        device._init_state(rng)
        return device

    def _init_state(self, rng: random.Random) -> None:
        self.soc = rng.uniform(0.6, 0.95)
        self.tach = rng.randrange(5_000, 60_000)
        self.boot_count = rng.randrange(1, 6)
        self.lat, self.lon = self.home_lat, self.home_lon
        self.browned_out = False
        self.t = None  # time the state was last advanced to
        self.pending_status = set(ST_NAMES)  # announce firmware and boot count on first report
        self.applied = set()  # one-shot scenarios already applied
        # Separate streams, so switching on message faults doesn't change the physics.
        self.rng = random.Random(f"{self.seed}:{self.device_id}:physics")
        self.fault_rng = random.Random(f"{self.seed}:{self.device_id}:faults")

    # ---------- scenarios ----------

    def attach(self, scenario: Scenario, run_start: float) -> None:
        begin, end = scenario.window(run_start)
        self.scenarios.append((scenario, begin, end))

    def active(self, name: str, t: float) -> Scenario | None:
        for scenario, begin, end in self.scenarios:
            if scenario.name == name and begin <= t < end:
                return scenario
        return None

    def has_scenario(self, name: str) -> bool:
        return any(s.name == name for s, _, _ in self.scenarios)

    # ---------- state over time ----------

    def _local(self, t: float) -> datetime:
        return datetime.fromtimestamp(t, self.tz)

    def sun(self, t: float) -> float:
        local = self._local(t)
        hour = local.hour + local.minute / 60 + local.second / 3600
        return physics.clear_sky(hour, local.date()) * physics.cloud_factor(self.seed, local.date())

    def _day_factor(self, d: date) -> float:
        return random.Random(f"{self.seed}:{self.device_id}:day:{d.isoformat()}").uniform(0.85, 1.15)

    def advance(self, t: float) -> None:
        """Move the state forward to time t in steps of at most 5 minutes."""
        if self.t is None:
            self.t = t
        self._apply_one_shots(t)
        while self.t < t:
            dt = min(300.0, t - self.t)
            self._step(self.t + dt / 2, dt)
            self.t += dt

    def _step(self, mid: float, dt: float) -> None:
        hours = dt / 3600
        draining = self.active("battery_drain", mid)
        panel_ok = not self.active("solar_fault", mid)
        charge = physics.CHARGE_PER_HOUR * self.sun(mid) if panel_ok and not draining else 0.0
        drain = 0.0 if self.browned_out else physics.BASE_DRAIN_PER_HOUR
        if draining and not self.browned_out:
            drain += draining.param("rate")
        self.soc = min(1.0, max(0.0, self.soc + (charge - drain) * hours))

        if not self.browned_out and self.soc <= 0.0:
            self.browned_out = True
        elif self.browned_out and self.soc >= physics.RESTART_SOC:
            self.browned_out = False
            self.boot_count += 1
            self.pending_status.update(ST_NAMES)

        # The tap is mechanical, but a tracker without power counts nothing.
        if not self.browned_out:
            local = self._local(mid)
            per_hour = self.tokens_per_day * physics.DEMAND_SHARE[local.hour] * self._day_factor(local.date())
            self.tach += physics.poisson(self.rng, per_hour * hours)

    def _apply_one_shots(self, t: float) -> None:
        for scenario, begin, _ in self.scenarios:
            if scenario.name not in ONE_SHOT or begin > t:
                continue
            key = (scenario.name, begin)
            if key in self.applied:
                continue
            self.applied.add(key)
            if scenario.name == "moved":
                bearing = self.rng.uniform(0, 2 * math.pi)
                metres = scenario.param("distance")
                self.lat += metres * math.cos(bearing) / _METRES_PER_DEGREE
                self.lon += metres * math.sin(bearing) / (_METRES_PER_DEGREE * math.cos(math.radians(self.lat)))
            else:  # counter_reset
                self.tach = 0
                self.boot_count += 1
                self.pending_status.update(ST_NAMES)

    def force_dispenses(self, count: int) -> None:
        if not self.browned_out:
            self.tach += count

    def is_reporting(self, t: float) -> bool:
        return not self.browned_out and not self.active("silent", t)

    # ---------- what the tracker sends ----------

    def readings(self, t: float) -> list[tuple[str, str, object]]:
        """(type, name, value) for one report at time t. Call advance(t) first."""
        sun = 0.0 if self.active("solar_fault", t) else self.sun(t)
        solar = physics.solar_voltage(sun)
        solar = round(max(0.0, solar + self.rng.gauss(0, 0.05)), 2) if solar > 0 else 0.0
        charging = sun > 0 and not self.active("battery_drain", t) and self.soc < 1.0
        bat = physics.battery_voltage(self.soc) + (physics.CHARGING_BUMP_V * min(1.0, sun * 2) if charging else 0)
        bat = round(bat + self.rng.gauss(0, 0.01), 2)
        rssi = int(min(-51, max(-113, round(self.rssi_base + self.rng.gauss(0, 3)))))
        jitter = 4.0 / _METRES_PER_DEGREE  # GPS noise of a few metres
        lat = round(self.lat + self.rng.gauss(0, jitter), 6)
        lon = round(self.lon + self.rng.gauss(0, jitter), 6)

        values = [("tel", "bat", bat), ("tel", "solar", solar), ("tel", "rssi", rssi),
                  ("tel", "lat", lat), ("tel", "lon", lon), ("tel", "tach", self.tach)]
        if "fw" in self.pending_status:
            values.append(("st", "fw", FIRMWARE))
        if "boot" in self.pending_status:
            values.append(("st", "boot", self.boot_count))
        self.pending_status.clear()
        return values

    def messages(self, t: float, values, ts_mode: str) -> list[Message]:
        """Turn readings into MQTT messages, applying any message-level faults."""
        ts = int(t) if ts_mode == "real" else 0
        out = []
        for kind, name, val in values:
            topic = f"{TOPIC_PREFIX}/d/{self.device_id}/{kind}/{name}"
            body = {"v": 1, "ts": ts, "sid": self.sids[name], "val": val}
            if self._fault("null_value", t):
                body["val"] = None
            if self._fault("unknown_version", t):
                body["v"] = 2
            payload = json.dumps(body)
            if self._fault("invalid_json", t):
                payload = payload[: -self.fault_rng.randint(2, 8)]
            if self._fault("malformed_topic", t):
                topic = self.fault_rng.choice([
                    f"{TOPIC_PREFIX}/d/{self.device_id}/{kind}",
                    f"{TOPIC_PREFIX}/d/{self.device_id}/{kind}/{name}/extra",
                    f"{TOPIC_PREFIX}/x/{self.device_id}/{kind}/{name}",
                    f"{TOPIC_PREFIX}/d/not-a-uuid/{kind}/{name}",
                ])
            out.append(Message(topic, payload))
            if self._fault("duplicate", t):
                out.append(Message(topic, payload))
        return out

    def _fault(self, name: str, t: float) -> bool:
        scenario = self.active(name, t)
        return scenario is not None and self.fault_rng.random() < scenario.param("p")

    def manifest(self) -> dict:
        entry = {"device_id": self.device_id, "own": self.own, "label": self.label, "site": self.site,
                 "lat": self.home_lat, "lon": self.home_lon}
        if self.own:
            entry.update({"litres_per_token": LITRES_PER_TOKEN, "sids": self.sids})
        return entry
