"""Where messages go: the MQTT broker, a JSONL file, or stdout."""

import json
import logging
import random
import ssl
import threading
import time
from datetime import datetime, timezone

from .device import Message

log = logging.getLogger("tokentap_sim")


class JsonlSink:
    """One JSON object per line: topic, raw payload and the time a subscriber would have received it."""

    def __init__(self, stream, seed: int):
        self.stream = stream
        self.rng = random.Random(f"{seed}:latency")

    def send(self, message: Message, t: float) -> None:
        received = t + self.rng.uniform(0.3, 4.0)  # cellular and broker latency
        line = {"topic": message.topic, "payload": message.payload,
                "received_at": datetime.fromtimestamp(received, timezone.utc).isoformat(timespec="milliseconds")}
        self.stream.write(json.dumps(line) + "\n")

    def close(self) -> None:
        self.stream.flush()


class StdoutSink:
    def send(self, message: Message, t: float) -> None:
        print(message.topic, message.payload, flush=True)

    def close(self) -> None:
        pass


class MqttSink:
    """Publishes with QoS 1 over MQTT 5 and TLS with a client certificate."""

    def __init__(self, *, host: str, port: int, client_id: str, ca: str, cert: str, key: str,
                 connect_timeout: float = 60.0):
        import paho.mqtt.client as mqtt  # only needed when publishing

        self._mqtt = mqtt
        self._connected = threading.Event()
        self._lock = threading.Lock()
        self._outstanding = 0
        self._closing = False
        self.failed = 0
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv5)
        # A standard SSL context (verifies the CA and hostname) instead of tls_set(),
        # which uses ssl.PROTOCOL_TLSv1_2 and breaks on newer Pythons.
        context = ssl.create_default_context(cafile=ca)
        context.load_cert_chain(certfile=cert, keyfile=key)
        client.tls_set_context(context)
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_publish = self._on_publish
        self.client = client
        log.info("connecting to %s:%s as %s", host, port, client_id)
        client.connect_async(host, port, keepalive=30, clean_start=True)
        client.loop_start()  # retries the first connection and reconnects later
        if not self._connected.wait(connect_timeout):
            client.loop_stop()
            raise ConnectionError(f"could not connect to {host}:{port} within {connect_timeout:.0f} s")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("broker refused connection: %s", reason_code)
            return
        log.info("connected")
        self._connected.set()

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self._connected.clear()
        if not self._closing:
            log.warning("disconnected (%s); paho will reconnect", reason_code)

    def _on_publish(self, client, userdata, mid, reason_code, properties):
        with self._lock:
            self._outstanding -= 1
        if reason_code.is_failure:
            self.failed += 1
            log.error("broker rejected message %s: %s", mid, reason_code)

    def send(self, message: Message, t: float) -> None:
        with self._lock:
            self._outstanding += 1
        # While disconnected, paho queues QoS 1 messages and sends them after reconnecting.
        self.client.publish(message.topic, message.payload, qos=1)

    def close(self, timeout: float = 120.0) -> None:
        deadline = time.time() + timeout
        while self._outstanding > 0 and time.time() < deadline:
            time.sleep(0.1)
        if self._outstanding > 0:
            log.warning("%d messages not acknowledged before closing", self._outstanding)
        self._closing = True
        self.client.disconnect()
        self.client.loop_stop()
