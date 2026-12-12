"""Runs a set of devices against a clock and hands their messages to a sink."""

import heapq
import logging
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .device import Device
from .scenarios import Scenario

log = logging.getLogger("tokentap_sim")

REGULAR, BEFORE_MIDNIGHT, EXTRA = "regular", "before_midnight", "extra"


class RealClock:
    """Waits in real time (live mode)."""

    def now(self) -> float:
        return time.time()

    def wait_until(self, t: float) -> None:
        delay = t - time.time()
        if delay > 0:
            time.sleep(delay)


class InstantClock:
    """Doesn't wait (backfill mode)."""

    def __init__(self, start: float):
        self.start = start

    def now(self) -> float:
        return self.start

    def wait_until(self, t: float) -> None:
        pass


class Simulation:
    def __init__(self, *, seed: int, own: int, foreign: int, interval: float, tz: str,
                 ts_mode: str, scenarios: list[Scenario]):
        self.tz = ZoneInfo(tz)
        self.interval = interval
        self.ts_mode = ts_mode
        self.scenarios = scenarios
        self.devices = [Device.create(seed, True, i, self.tz) for i in range(own)]
        self.devices += [Device.create(seed, False, i, self.tz) for i in range(foreign)]
        for scenario in scenarios:
            if scenario.device is not None and not 0 <= scenario.device < own:
                raise ValueError(f"scenario {scenario.name}: device={scenario.device}, "
                                 f"but there are only {own} own devices (0..{own - 1})")

    @property
    def own_devices(self) -> list[Device]:
        return [d for d in self.devices if d.own]

    def run(self, clock, sink, *, start: float, until: float | None = None,
            stagger: float | None = None, on_report=None) -> int:
        """Report every device each interval from `start` until `until` (or forever).

        Devices are spread over `stagger` seconds (default: the whole interval),
        so they don't all report at the same moment. Returns the number of messages sent.
        """
        for device in self.own_devices:
            for scenario in self.scenarios:
                if scenario.applies_to(device.index):
                    device.attach(scenario, start)
        stagger = self.interval if stagger is None else stagger
        queue, seq = [], 0
        for i, device in enumerate(self.devices):
            device.advance(start)
            queue.append((start + device.phase * stagger, seq, i, REGULAR))
            seq += 1
        heapq.heapify(queue)

        sent = 0
        while queue:
            t, _, i, kind = heapq.heappop(queue)
            if until is not None and t >= until:
                break
            clock.wait_until(t)
            device = self.devices[i]
            device.advance(t)
            if kind == BEFORE_MIDNIGHT:
                scenario = device.active("midnight_dispense", t)
                if scenario:
                    device.force_dispenses(scenario.param("count"))
            if device.is_reporting(t):
                values = device.readings(t)
                for message in device.messages(t, values, self.ts_mode):
                    sink.send(message, t)
                    sent += 1
                if on_report:
                    on_report(device, t, values)
            if kind == REGULAR:
                heapq.heappush(queue, (t + self.interval, seq, i, REGULAR))
                seq += 1
                if device.has_scenario("midnight_dispense"):
                    midnight = self._next_midnight(t)
                    if midnight <= t + self.interval:
                        heapq.heappush(queue, (midnight - 10, seq, i, BEFORE_MIDNIGHT))
                        heapq.heappush(queue, (midnight + 10, seq + 1, i, EXTRA))
                        seq += 2
        return sent

    def _next_midnight(self, t: float) -> float:
        local = datetime.fromtimestamp(t, self.tz)
        next_day = (local + timedelta(days=1)).date()
        return datetime(next_day.year, next_day.month, next_day.day, tzinfo=self.tz).timestamp()
