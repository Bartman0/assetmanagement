"""The MQTT half of the ingest service: connect, receive, hand over to the store.

One long-lived connection with a persistent session (clean start off, session
expiry 3600 s), so the broker queues our messages while we are away. Messages
are acknowledged only after they are stored. If the database stays unreachable,
the service stops without acknowledging; after a restart the broker delivers
the unacknowledged messages again.

Run exactly one instance: a second one with the same client ID takes over the
session from the first, and one with another client ID gets every message too.
"""
import datetime
import logging
import ssl
import threading
import time
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Optional

from django.db import InterfaceError, OperationalError, connection
from django.utils import timezone

from . import parsing
from .ingest import Store

log = logging.getLogger('telemetry.ingest')

DB_RETRIES = 3
CERT_CHECK_SECONDS = 24 * 3600


@dataclass(frozen=True)
class MqttSettings:
    host: str
    port: int
    client_id: str
    topic: str
    ca_cert: str
    client_cert: str
    client_key: str
    session_expiry: int = 3600
    delayed_window: float = 30.0  # seconds after a resumed session in which messages count as backlog
    keepalive: int = 60

    @classmethod
    def from_env(cls) -> 'MqttSettings':
        from decouple import config

        return cls(
            host=config('MQTT_HOST'),
            port=config('MQTT_PORT', default=8883, cast=int),
            client_id=config('MQTT_CLIENT_ID'),
            topic=config('MQTT_TOPIC', default='t/post1/prac1/#'),
            ca_cert=config('MQTT_CA_CERT'),
            client_cert=config('MQTT_CLIENT_CERT'),
            client_key=config('MQTT_CLIENT_KEY'),
            session_expiry=config('MQTT_SESSION_EXPIRY', default=3600, cast=int),
            delayed_window=config('MQTT_DELAYED_WINDOW', default=30, cast=float),
        )


class FatalError(Exception):
    """The service can't go on; stop without acknowledging the current message."""


class IngestService:
    def __init__(self, settings: MqttSettings, store: Optional[Store] = None,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self.settings = settings
        self.store = store or Store()
        self.clock = clock
        self.sleep = sleep
        self.stop = threading.Event()
        self.fatal: Optional[BaseException] = None
        self.client = None
        self._connected_at: Optional[float] = None
        self._connected = False
        self._resumed = False
        self._counts = Counter()
        self._lock = threading.Lock()

    # ---------- message handling (no broker needed, so it can be tested) ----------

    def is_backlog(self) -> bool:
        """True right after a reconnect that resumed our session: the broker is replaying its queue."""
        return (self._resumed and self._connected_at is not None
                and self.clock() - self._connected_at <= self.settings.delayed_window)

    def handle(self, topic: str, payload: bytes, received_at: datetime.datetime) -> str:
        """Parse and store one message. Returns the outcome; raises FatalError if the database is gone."""
        parsed = parsing.parse(topic, payload, received_at)
        if isinstance(parsed, parsing.Rejection):
            log.warning('rejected %s (%s): %s; payload %r', topic[:120], parsed.reason, parsed.detail, payload[:200])
            outcome = f'rejected:{parsed.reason}'
        else:
            outcome = self._store(parsed, self.is_backlog())
        self._count(outcome)
        return outcome

    def _store(self, parsed: parsing.ParsedReading, delayed: bool) -> str:
        for attempt in range(1, DB_RETRIES + 1):
            try:
                return self.store.save(parsed, delayed)
            except (OperationalError, InterfaceError) as exc:
                log.warning('database error (attempt %d of %d): %s', attempt, DB_RETRIES, exc)
                connection.close()  # the next query opens a fresh connection
                self.store.forget()
                if attempt == DB_RETRIES:
                    raise FatalError('database unreachable') from exc
                self.sleep(2 ** attempt)
            except Exception:
                # A bug or a message we can't handle. Drop it rather than crash, or the
                # broker would redeliver it after every restart.
                log.exception('could not store message from %s; dropping it', parsed.device_id)
                return 'error'
        raise AssertionError('unreachable')

    def _count(self, outcome: str) -> None:
        with self._lock:
            self._counts['received'] += 1
            self._counts[outcome] += 1

    def take_counts(self) -> Counter:
        with self._lock:
            counts, self._counts = self._counts, Counter()
        return counts

    # ---------- MQTT callbacks ----------

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error('broker refused the connection: %s', reason_code)
            return
        self._connected_at = self.clock()
        self._connected = True
        self._resumed = bool(flags.session_present)
        log.info('connected to %s:%s as %s (%s)', self.settings.host, self.settings.port, self.settings.client_id,
                 'resumed session: queued messages follow' if self._resumed else 'new session')
        # Subscribing again is harmless when the session already has it, and needed when it expired.
        client.subscribe(self.settings.topic, qos=1)

    def on_subscribe(self, client, userdata, mid, reason_codes, properties):
        for code in reason_codes:
            if code.is_failure:
                log.error('subscription to %s refused: %s', self.settings.topic, code)
            else:
                log.info('subscribed to %s (QoS %s)', self.settings.topic, code.value)

    def on_connect_fail(self, client, userdata):
        """The connection failed before MQTT started: TLS (certificates), DNS or network. paho retries.

        paho itself only logs this at debug level, so without this a broken
        certificate would look like a quiet broker. See docs/runbook-tokentap.md.
        """
        self._connected = False
        log.warning('could not connect to %s:%s (TLS, DNS or network); retrying',
                    self.settings.host, self.settings.port)

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self._connected = False
        if not self.stop.is_set():
            log.warning('disconnected (%s); reconnecting', reason_code)

    def on_message(self, client, userdata, message):
        received_at = timezone.now()  # before anything else: this is the event time when ts is unusable
        if self.fatal:
            return  # stopping: leave it unacknowledged so the broker delivers it again
        try:
            self.handle(message.topic, message.payload, received_at)
        except FatalError as exc:
            log.error('%s; stopping without acknowledging, the broker will deliver it again', exc)
            self.fatal = exc
            self.stop.set()
            return
        except Exception:
            # Never let an exception reach paho: it would end the network thread.
            log.exception('could not handle message on %s; dropping it', message.topic[:120])
            self._count('error')
        client.ack(message.mid, message.qos)

    # ---------- running ----------

    def build_client(self):
        import paho.mqtt.client as mqtt
        from paho.mqtt.packettypes import PacketTypes
        from paho.mqtt.properties import Properties

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.settings.client_id,
                             protocol=mqtt.MQTTv5, manual_ack=True)
        # A standard SSL context checks the CA and the hostname, and works on every Python version
        # (tls_set() relies on ssl.PROTOCOL_TLSv1_2, which newer Pythons dropped).
        context = ssl.create_default_context(cafile=self.settings.ca_cert)
        context.load_cert_chain(certfile=self.settings.client_cert, keyfile=self.settings.client_key)
        client.tls_set_context(context)
        client.reconnect_delay_set(min_delay=1, max_delay=60)
        client.on_connect = self.on_connect
        client.on_connect_fail = self.on_connect_fail
        client.on_subscribe = self.on_subscribe
        client.on_disconnect = self.on_disconnect
        client.on_message = self.on_message
        properties = Properties(PacketTypes.CONNECT)
        properties.SessionExpiryInterval = self.settings.session_expiry
        client.connect_async(self.settings.host, self.settings.port, keepalive=self.settings.keepalive,
                             clean_start=False, properties=properties)
        return client

    def run(self, heartbeat_seconds: float = 60) -> int:
        """Run until stopped; returns the process exit code."""
        self.client = self.build_client()
        self.client.loop_start()  # also retries the first connection
        next_heartbeat = self.clock() + heartbeat_seconds
        self.check_certificate()
        next_cert_check = self.clock() + CERT_CHECK_SECONDS
        try:
            while not self.stop.wait(1):
                if self.clock() >= next_heartbeat:
                    self._log_heartbeat(heartbeat_seconds)
                    next_heartbeat += heartbeat_seconds
                if self.clock() >= next_cert_check:
                    self.check_certificate()
                    next_cert_check += CERT_CHECK_SECONDS
        finally:
            self.client.disconnect()
            self.client.loop_stop()
            self._log_heartbeat(None)
        return 1 if self.fatal else 0

    def check_certificate(self) -> Optional[str]:
        """Log the client certificate's expiry; mail the operators when it is close. At start and daily."""
        from . import ops
        try:
            expires = ops.certificate_expiry(self.settings.client_cert)
            warning = ops.certificate_warning(self.settings.client_cert)
        except Exception as exc:  # never stop the service over this check
            log.warning('could not read the client certificate %s: %s', self.settings.client_cert, exc)
            return None
        if warning:
            ops.notify_ops('MQTT client certificate', warning)
        else:
            log.info('client certificate valid until %s', expires.strftime('%Y-%m-%d %H:%M UTC'))
        return warning

    def _log_heartbeat(self, seconds: Optional[float]) -> None:
        """One line per minute, e.g. "heartbeat last 60 s: received 12, stored 10, rejected 1 (duplicate 1, ...)".

        The first three numbers are what docs/runbook-tokentap.md tells you to look at.
        """
        counts = self.take_counts()
        received = counts.pop('received', 0)
        rejected = sum(v for k, v in counts.items() if k.startswith('rejected:'))
        detail = ', '.join(f'{key} {value}' for key, value in sorted(counts.items()) if key != 'stored')
        span = f'last {seconds:g} s' if seconds else 'since last report'
        log.info('heartbeat %s: received %d, stored %d, rejected %d%s%s', span, received, counts.get('stored', 0),
                 rejected, f' ({detail})' if detail else '', '' if self._connected else '; NOT CONNECTED to the broker')
