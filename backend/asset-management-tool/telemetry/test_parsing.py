import datetime
import json
import uuid
from unittest import TestCase

from telemetry import parsing
from telemetry.parsing import ParsedReading, Rejection, parse

DEVICE = '019c5bb4-3b64-73af-a994-383beb90a99c'
SID = '019c5bbe-ed51-7cf4-ae01-6ba219920829'
TOPIC = f't/post1/prac1/d/{DEVICE}/tel/bat'
RECEIVED = datetime.datetime(2026, 12, 29, 12, 0, tzinfo=datetime.timezone.utc)


def body(**fields):
    message = {'v': 1, 'ts': 0, 'sid': SID, 'val': 3.91}
    message.update(fields)
    return json.dumps(message).encode()


def rejected(result, reason):
    return isinstance(result, Rejection) and result.reason == reason


class ParseValidTests(TestCase):
    def test_valid_reading_with_ts_zero_uses_receive_time(self):
        result = parse(TOPIC, body(), RECEIVED)
        self.assertEqual(result, ParsedReading(
            device_id=uuid.UUID(DEVICE), kind='tel', name='bat', sid=uuid.UUID(SID), value=3.91, value_text='',
            format_version=1, ts_raw=0, received_at=RECEIVED, event_at=RECEIVED, event_at_source='received'))

    def test_usable_ts_becomes_the_event_time(self):
        ts = int((RECEIVED - datetime.timedelta(minutes=10)).timestamp())
        result = parse(TOPIC, body(ts=ts), RECEIVED)
        self.assertEqual(result.event_at, RECEIVED - datetime.timedelta(minutes=10))
        self.assertEqual(result.event_at_source, 'device')
        self.assertEqual(result.ts_raw, ts)

    def test_status_message_with_text_value(self):
        result = parse(f't/post1/prac1/d/{DEVICE}/st/fw', body(val='1.4.2'), RECEIVED)
        self.assertEqual((result.kind, result.name, result.value, result.value_text), ('st', 'fw', None, '1.4.2'))

    def test_null_value_is_kept_as_empty(self):
        result = parse(TOPIC, body(val=None), RECEIVED)
        self.assertIsInstance(result, ParsedReading)
        self.assertEqual((result.value, result.value_text), (None, ''))

    def test_integer_and_boolean_values(self):
        self.assertEqual(parse(TOPIC, body(val=12345), RECEIVED).value, 12345.0)
        self.assertEqual(parse(TOPIC, body(val=True), RECEIVED).value, 1.0)

    def test_uppercase_uuids_are_accepted(self):
        result = parse(f't/post1/prac1/d/{DEVICE.upper()}/tel/bat', body(sid=SID.upper()), RECEIVED)
        self.assertEqual(result.device_id, uuid.UUID(DEVICE))


class EventTimeTests(TestCase):
    def check(self, ts, expected_source):
        result = parse(TOPIC, body(ts=ts), RECEIVED)
        self.assertEqual(result.event_at_source, expected_source, ts)
        if expected_source == 'received':
            self.assertEqual(result.event_at, RECEIVED)
        return result

    def test_ts_in_the_future_beyond_five_minutes_is_not_trusted(self):
        self.check(int((RECEIVED + datetime.timedelta(minutes=6)).timestamp()), 'received')
        self.check(int((RECEIVED + datetime.timedelta(minutes=5)).timestamp()), 'device')

    def test_ts_before_2024_is_not_trusted(self):
        self.check(int(datetime.datetime(2023, 12, 31, 23, 59, tzinfo=datetime.timezone.utc).timestamp()), 'received')
        self.check(int(parsing.EARLIEST_DEVICE_TIME.timestamp()), 'device')

    def test_missing_or_odd_ts(self):
        message = {'v': 1, 'sid': SID, 'val': 1}
        self.assertEqual(parse(TOPIC, json.dumps(message).encode(), RECEIVED).event_at_source, 'received')
        self.assertIsNone(self.check('soon', 'received').ts_raw)
        self.check(-5, 'received')
        self.check(10 ** 30, 'received')  # far beyond any date
        self.assertEqual(self.check(int(RECEIVED.timestamp()) - 60.7, 'device').ts_raw, int(RECEIVED.timestamp()) - 61)


class ParseRejectionTests(TestCase):
    def test_malformed_topics(self):
        for topic in [
            f't/post1/prac1/d/{DEVICE}/tel',  # name missing
            f't/post1/prac1/d/{DEVICE}/tel/bat/extra',
            f't/post1/prac1/x/{DEVICE}/tel/bat',
            f't/post2/prac1/d/{DEVICE}/tel/bat',
            't/post1/prac1/d/not-a-uuid/tel/bat',
            f't/post1/prac1/d/{DEVICE}/cmd/bat',
            f't/post1/prac1/d/{DEVICE}/tel/',
            f't/post1/prac1/d/{DEVICE}/tel/{"x" * 33}',
        ]:
            self.assertTrue(rejected(parse(topic, body(), RECEIVED), 'bad_topic'), topic)

    def test_invalid_json(self):
        for payload in [body()[:-5], b'', b'\xff\xfe', b'[1, 2]', b'"text"', b'{"v": 1, "val": NaN}']:
            self.assertTrue(rejected(parse(TOPIC, payload, RECEIVED), 'bad_json'), payload)

    def test_unknown_version(self):
        for version in [2, 0, '1', None, True, 1.0]:
            self.assertTrue(rejected(parse(TOPIC, body(v=version), RECEIVED), 'unknown_version'), version)

    def test_bad_sid_or_value(self):
        self.assertTrue(rejected(parse(TOPIC, body(sid='nope'), RECEIVED), 'bad_body'))
        self.assertTrue(rejected(parse(TOPIC, body(sid=None), RECEIVED), 'bad_body'))
        self.assertTrue(rejected(parse(TOPIC, body(val=[1, 2]), RECEIVED), 'bad_body'))
        self.assertTrue(rejected(parse(TOPIC, body(val='x' * 65), RECEIVED), 'bad_body'))
        self.assertTrue(rejected(parse(TOPIC, b'{"v": 1, "ts": 0, "sid": "%s", "val": 1e400}' % SID.encode(),
                                       RECEIVED), 'bad_body'))
