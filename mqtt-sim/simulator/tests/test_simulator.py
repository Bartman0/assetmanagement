import io
import json
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from tokentap_sim import physics
from tokentap_sim.device import TOPIC_PREFIX
from tokentap_sim.scenarios import parse_duration, parse_scenario
from tokentap_sim.sim import InstantClock, Simulation
from tokentap_sim.sinks import JsonlSink

TZ = ZoneInfo("Asia/Kathmandu")
END = datetime(2026, 12, 1, tzinfo=TZ).timestamp()  # local midnight
DAY = 86400


def backfill(days=2, scenarios=(), own=2, foreign=2, seed=42, ts_mode="real"):
    """Run a backfill and return the parsed JSONL lines."""
    sim = Simulation(seed=seed, own=own, foreign=foreign, interval=900, tz="Asia/Kathmandu",
                     ts_mode=ts_mode, scenarios=[parse_scenario(s) for s in scenarios])
    out = io.StringIO()
    sim.run(InstantClock(END - days * DAY), JsonlSink(out, seed), start=END - days * DAY, until=END)
    return sim, [json.loads(line) for line in out.getvalue().splitlines()]


def series(lines, device_id, name):
    """(ts, val) for one device and name, from well-formed messages only."""
    result = []
    for line in lines:
        if line["topic"] == f"{TOPIC_PREFIX}/d/{device_id}/tel/{name}":
            body = json.loads(line["payload"])
            result.append((body["ts"], body["val"]))
    return result


# ---------- physics ----------

def test_no_sun_at_night_in_kathmandu():
    d = date(2026, 12, 1)
    assert physics.clear_sky(2.0, d) == 0.0
    assert physics.clear_sky(22.0, d) == 0.0
    assert physics.clear_sky(12.0, d) > 0.9


def test_days_are_longer_in_june():
    assert physics.day_length_hours(date(2026, 6, 21)) > 13.5
    assert physics.day_length_hours(date(2026, 12, 21)) < 10.6


def test_battery_voltage_stays_within_li_ion_range():
    voltages = [physics.battery_voltage(s / 100) for s in range(-10, 111)]
    assert min(voltages) == pytest.approx(3.30)
    assert max(voltages) == pytest.approx(4.18)
    assert voltages == sorted(voltages)


def test_monsoon_days_are_cloudier():
    june = [physics.cloud_factor(42, date(2026, 7, d)) for d in range(1, 31)]
    december = [physics.cloud_factor(42, date(2026, 12, d)) for d in range(1, 31)]
    assert max(june) <= 0.6 <= min(december)


# ---------- scenarios ----------

def test_parse_scenario():
    s = parse_scenario("battery_drain:device=1,start=2h,duration=30m,rate=0.2")
    assert (s.name, s.device, s.start, s.duration, s.param("rate")) == ("battery_drain", 1, 7200, 1800, 0.2)
    assert parse_scenario("silent:device=all").device is None
    assert parse_scenario("moved").param("distance") == 500.0


@pytest.mark.parametrize("text", ["nope", "silent:device", "silent:speed=3", "moved:start=soon"])
def test_parse_scenario_rejects_bad_input(text):
    with pytest.raises(ValueError):
        parse_scenario(text)


def test_parse_duration():
    assert [parse_duration(x) for x in ["90", "90s", "15m", "2h", "1.5d"]] == [90, 90, 900, 7200, 129600]


# ---------- devices and messages ----------

def test_same_seed_gives_same_output_and_other_seed_does_not():
    _, a = backfill()
    _, b = backfill()
    _, c = backfill(seed=7)
    assert a == b
    assert a != c


def test_own_device_ids_do_not_depend_on_number_of_foreign_devices():
    few, _ = backfill(days=0, foreign=1)
    many, _ = backfill(days=0, foreign=9)
    assert [d.device_id for d in few.own_devices] == [d.device_id for d in many.own_devices]


def test_messages_follow_the_contract():
    sim, lines = backfill(days=1)
    for line in lines:
        parts = line["topic"].split("/")
        assert parts[:4] == ["t", "post1", "prac1", "d"] and len(parts) == 7
        assert uuid.UUID(parts[4]).version == 7
        assert parts[5] in ("tel", "st")
        body = json.loads(line["payload"])
        assert set(body) == {"v", "ts", "sid", "val"} and body["v"] == 1
        assert uuid.UUID(body["sid"]).version == 7


def test_every_device_reports_six_values_every_15_minutes():
    sim, lines = backfill(days=1)
    for device in sim.devices:
        assert len(series(lines, device.device_id, "bat")) == 96


def test_ts_zero_mode():
    _, lines = backfill(days=1, ts_mode="zero")
    assert {json.loads(line["payload"])["ts"] for line in lines} == {0}


def test_tach_only_goes_up_and_daily_volume_is_plausible():
    sim, lines = backfill(days=3)
    for device in sim.devices:
        values = [v for _, v in series(lines, device.device_id, "tach")]
        assert values == sorted(values)
        per_day = (values[-1] - values[0]) / 3
        assert 50 < per_day < 200


def test_values_stay_in_range_and_solar_is_zero_at_night():
    sim, lines = backfill(days=2)
    for device in sim.devices:
        assert all(3.3 <= v <= 4.25 for _, v in series(lines, device.device_id, "bat"))
        assert all(-113 <= v <= -51 for _, v in series(lines, device.device_id, "rssi"))
        for ts, v in series(lines, device.device_id, "solar"):
            hour = datetime.fromtimestamp(ts, TZ).hour
            if hour < 5 or hour >= 20:
                assert v == 0.0
            assert 0.0 <= v <= physics.SOLAR_MAX_V + 0.3


def test_status_is_sent_at_first_report():
    sim, lines = backfill(days=1)
    first = [line["topic"] for line in lines if sim.devices[0].device_id in line["topic"]][:8]
    assert first[-2:] == [f"{TOPIC_PREFIX}/d/{sim.devices[0].device_id}/st/{n}" for n in ("fw", "boot")]


# ---------- scenario effects ----------

def test_battery_drain_leads_to_low_battery_then_silence():
    sim, lines = backfill(days=2, scenarios=["battery_drain:device=0,rate=0.2"])
    bat = series(lines, sim.devices[0].device_id, "bat")
    assert min(v for _, v in bat) < 3.5
    assert len(bat) < 96 * 2  # browned out for part of the run
    assert len(series(lines, sim.devices[1].device_id, "bat")) == 96 * 2  # other device unaffected


def test_solar_fault_reads_zero():
    sim, lines = backfill(days=2, scenarios=["solar_fault:device=1"])
    assert {v for _, v in series(lines, sim.devices[1].device_id, "solar")} == {0.0}
    assert max(v for _, v in series(lines, sim.devices[0].device_id, "solar")) > 3


def test_silent_window():
    sim, lines = backfill(days=1, scenarios=["silent:device=0,start=6h,duration=3h"])
    assert len(series(lines, sim.devices[0].device_id, "bat")) == 96 - 12


def test_moved_jumps_position():
    sim, lines = backfill(days=1, scenarios=["moved:device=0,start=12h,distance=1000"])
    lat = [v for _, v in series(lines, sim.devices[0].device_id, "lat")]
    lon = [v for _, v in series(lines, sim.devices[0].device_id, "lon")]
    jumps = [abs(lat[i + 1] - lat[i]) + abs(lon[i + 1] - lon[i]) for i in range(len(lat) - 1)]
    assert sum(j > 0.005 for j in jumps) == 1  # exactly one jump of several hundred metres
    assert max(jumps[:40]) < 0.001  # otherwise only GPS jitter


def test_counter_reset():
    sim, lines = backfill(days=1, scenarios=["counter_reset:device=0,start=12h"])
    tach = [v for _, v in series(lines, sim.devices[0].device_id, "tach")]
    drops = [i for i in range(len(tach) - 1) if tach[i + 1] < tach[i]]
    assert len(drops) == 1 and tach[drops[0] + 1] < 50
    boots = [line for line in lines if line["topic"].endswith(f"{sim.devices[0].device_id}/st/boot")]
    assert len(boots) == 2


def test_midnight_dispense_reports_around_local_midnight():
    sim, lines = backfill(days=2, scenarios=["midnight_dispense:device=0"])
    times = {datetime.fromtimestamp(ts, TZ).strftime("%H:%M:%S")
             for ts, _ in series(lines, sim.devices[0].device_id, "tach")}
    assert {"23:59:50", "00:00:10"} <= times


def test_message_faults():
    sim, lines = backfill(days=2, scenarios=[
        "duplicate:p=0.1", "null_value:p=0.1", "unknown_version:p=0.1",
        "malformed_topic:p=0.1", "invalid_json:p=0.1"])
    own = sim.devices[0].device_id
    mine = [line for line in lines if own in line["topic"]]
    bodies = []
    for line in mine:
        try:
            bodies.append(json.loads(line["payload"]))
        except ValueError:
            pass
    assert len(bodies) < len(mine)  # some invalid JSON
    assert any(b["val"] is None for b in bodies)
    assert any(b["v"] == 2 for b in bodies)
    assert any(len(line["topic"].split("/")) != 7 or "/x/" in line["topic"] for line in mine)
    pairs = [(line["topic"], line["payload"]) for line in mine]
    assert len(set(pairs)) < len(pairs)  # duplicates
    foreign = sim.devices[-1].device_id  # scenarios never touch foreign devices
    assert all(json.loads(line["payload"])["v"] == 1 for line in lines if foreign in line["topic"])


def test_message_faults_do_not_change_the_physics():
    sim, plain = backfill(days=1)
    _, faulty = backfill(days=1, scenarios=["null_value:p=0.3"])
    device = sim.devices[0].device_id
    plain_tach = [v for _, v in series(plain, device, "tach")]
    faulty_tach = [v for _, v in series(faulty, device, "tach")]
    assert [a for a, b in zip(plain_tach, faulty_tach) if b is not None] == [b for b in faulty_tach if b is not None]


def test_scenario_for_missing_device_is_rejected():
    with pytest.raises(ValueError):
        backfill(days=0, own=2, scenarios=["silent:device=5"])
