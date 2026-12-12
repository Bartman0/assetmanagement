"""Plain functions for the sun, the battery and water demand.

Everything here is deterministic given its inputs, so it is easy to test.
Values are working assumptions until Practica confirms units (see
docs/architecture-iot.md, "How we interpret the names").
"""

import math
import random
from datetime import date

# Battery: Li-ion state of charge (0..1) to open-circuit voltage.
_OCV_CURVE = [
    (0.00, 3.30),
    (0.05, 3.45),
    (0.15, 3.58),
    (0.30, 3.67),
    (0.50, 3.75),
    (0.70, 3.88),
    (0.85, 4.00),
    (1.00, 4.18),
]
CHARGE_PER_HOUR = 0.06  # state of charge gained per hour in full sun
BASE_DRAIN_PER_HOUR = 0.004  # tracker, modem and GPS
CHARGING_BUMP_V = 0.05  # voltage rises a little while charging
RESTART_SOC = 0.10  # a browned-out tracker boots again above this charge

SOLAR_MAX_V = 6.0  # small panel, open-circuit voltage in full sun

# Share of a day's dispenses per local hour: morning and evening peaks,
# little at midday, almost nothing at night.
_DEMAND = [
    0.2, 0.1, 0.1, 0.1, 0.3, 1.5, 4.0, 6.0, 5.5, 3.5, 2.5, 2.0,
    2.0, 2.0, 2.0, 2.5, 4.0, 5.5, 5.0, 3.0, 1.5, 0.8, 0.4, 0.3,
]
DEMAND_SHARE = [w / sum(_DEMAND) for w in _DEMAND]

MONSOON_MONTHS = (6, 7, 8, 9)


def day_length_hours(d: date) -> float:
    """Approximate day length around 27.7°N: ~10.4 h in December, ~13.8 h in June."""
    day_of_year = d.timetuple().tm_yday
    return 12.1 + 1.7 * math.sin(2 * math.pi * (day_of_year - 80) / 365)


def clear_sky(local_hour: float, d: date) -> float:
    """Sun strength 0..1 on a clear day, at a local hour (0..24). Solar noon is about 12:00."""
    length = day_length_hours(d)
    sunrise = 12.0 - length / 2
    if not sunrise < local_hour < sunrise + length:
        return 0.0
    return math.sin(math.pi * (local_hour - sunrise) / length) ** 1.2


def cloud_factor(seed: int, d: date) -> float:
    """How much sun gets through on a given day (0..1), the same for every device."""
    rng = random.Random(f"{seed}:cloud:{d.isoformat()}")
    if d.month in MONSOON_MONTHS:
        return rng.uniform(0.15, 0.6)
    return rng.uniform(0.6, 1.0)


def solar_voltage(sun: float) -> float:
    """Panel voltage for a sun strength 0..1. Rises quickly with light, then saturates."""
    if sun <= 0:
        return 0.0
    return SOLAR_MAX_V * (1 - math.exp(-4 * sun))


def battery_voltage(soc: float) -> float:
    """Open-circuit voltage for a state of charge 0..1 (linear between curve points)."""
    soc = min(1.0, max(0.0, soc))
    for (s0, v0), (s1, v1) in zip(_OCV_CURVE, _OCV_CURVE[1:]):
        if soc <= s1:
            return v0 + (v1 - v0) * (soc - s0) / (s1 - s0)
    return _OCV_CURVE[-1][1]


def poisson(rng: random.Random, lam: float) -> int:
    """Number of events in an interval with expected count `lam`."""
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1
