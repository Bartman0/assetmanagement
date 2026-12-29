"""Turn one MQTT message from a TokenTap tracker into a reading, or say why not.

Pure Python: no Django, no MQTT, so it is easy to test. The rules are in
docs/plan-mqtt-ingestion.md ("Event time when ts is 0") and the message format
in docs/architecture-iot.md ("Message contract").

    t/post1/prac1/d/{device-id}/{tel|st}/{name}
    {"v": 1, "ts": 0, "sid": "<uuid>", "val": 3.91}
"""
import datetime
import json
import math
import uuid
from dataclasses import dataclass
from typing import Optional, Union

TOPIC_PREFIX = ('t', 'post1', 'prac1', 'd')
KINDS = ('tel', 'st')
SUPPORTED_VERSIONS = (1,)
NAME_LENGTH = 32  # matches Reading.name
VALUE_TEXT_LENGTH = 64  # matches Reading.value_text

# ts counts as a real device time only from this date, and only if it is at
# most this far ahead of the time we received the message.
EARLIEST_DEVICE_TIME = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
MAX_CLOCK_AHEAD = datetime.timedelta(minutes=5)

DEVICE = 'device'
RECEIVED = 'received'


@dataclass(frozen=True)
class ParsedReading:
    device_id: uuid.UUID
    kind: str
    name: str
    sid: uuid.UUID
    value: Optional[float]
    value_text: str
    format_version: int
    ts_raw: Optional[int]
    received_at: datetime.datetime
    event_at: datetime.datetime
    event_at_source: str


@dataclass(frozen=True)
class Rejection:
    reason: str  # short and fixed, for counting: e.g. "bad_topic"
    detail: str


ParseResult = Union[ParsedReading, Rejection]


def parse(topic: str, payload: bytes, received_at: datetime.datetime) -> ParseResult:
    """Parse one message. `received_at` must be timezone-aware (UTC)."""
    parts = topic.split('/')
    if len(parts) != len(TOPIC_PREFIX) + 3 or tuple(parts[:len(TOPIC_PREFIX)]) != TOPIC_PREFIX:
        return Rejection('bad_topic', f'expected {"/".join(TOPIC_PREFIX)}/{{device-id}}/{{type}}/{{name}}')
    device_text, kind, name = parts[len(TOPIC_PREFIX):]
    device_id = _uuid(device_text)
    if device_id is None:
        return Rejection('bad_topic', f'device id is not a UUID: {device_text[:40]!r}')
    if kind not in KINDS:
        return Rejection('bad_topic', f'type must be tel or st, not {kind[:20]!r}')
    if not name or len(name) > NAME_LENGTH:
        return Rejection('bad_topic', f'name must be 1 to {NAME_LENGTH} characters')

    try:
        body = json.loads(payload.decode('utf-8'), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        return Rejection('bad_json', str(exc)[:200])
    if not isinstance(body, dict):
        return Rejection('bad_json', 'body is not a JSON object')

    version = body.get('v')
    if not _is_int(version) or version not in SUPPORTED_VERSIONS:
        return Rejection('unknown_version', f'v = {version!r}')

    sid = _uuid(body.get('sid'))
    if sid is None:
        return Rejection('bad_body', f'sid is not a UUID: {str(body.get("sid"))[:40]!r}')

    val = body.get('val')
    value, value_text = None, ''
    if _is_number(val):
        value = float(val)
    elif isinstance(val, bool):
        value = 1.0 if val else 0.0
    elif isinstance(val, float):
        return Rejection('bad_body', 'val is not a finite number')
    elif isinstance(val, str):
        if len(val) > VALUE_TEXT_LENGTH:
            return Rejection('bad_body', f'val is longer than {VALUE_TEXT_LENGTH} characters')
        value_text = val
    elif val is not None:
        return Rejection('bad_body', f'val has an unsupported type: {type(val).__name__}')

    ts = body.get('ts')
    ts_raw = int(ts) if _is_number(ts) else None  # missing or not a number: no device time
    event_at, source = event_time(ts_raw, received_at)

    return ParsedReading(
        device_id=device_id, kind=kind, name=name, sid=sid, value=value, value_text=value_text,
        format_version=version, ts_raw=ts_raw, received_at=received_at, event_at=event_at,
        event_at_source=source)


def event_time(ts_raw: Optional[int], received_at: datetime.datetime):
    """(event_at, source): the device time when usable, otherwise the receive time."""
    if ts_raw is not None:
        try:
            device_time = datetime.datetime.fromtimestamp(ts_raw, datetime.timezone.utc)
        except (OverflowError, OSError, ValueError):
            device_time = None
        if device_time and EARLIEST_DEVICE_TIME <= device_time <= received_at + MAX_CLOCK_AHEAD:
            return device_time, DEVICE
    return received_at, RECEIVED


def _uuid(text) -> Optional[uuid.UUID]:
    if not isinstance(text, str):
        return None
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def _is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name):
    raise ValueError(f'{name} is not valid JSON')
