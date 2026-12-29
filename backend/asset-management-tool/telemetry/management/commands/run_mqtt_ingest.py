"""Receive TokenTap telemetry from the MQTT broker and store it.

    python manage.py run_mqtt_ingest

Settings come from the environment (see .env.mqtt.example). Run exactly one
instance; see telemetry/service.py.
"""
import logging
import signal
import sys

from django.core.management.base import BaseCommand

from telemetry.service import IngestService, MqttSettings


class Command(BaseCommand):
    help = 'Receive TokenTap telemetry over MQTT and store it (run exactly one instance).'

    def handle(self, *args, **options):
        if not logging.getLogger().handlers:
            logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s',
                                stream=sys.stdout)
        logging.getLogger('telemetry').setLevel(logging.INFO)

        service = IngestService(MqttSettings.from_env())
        # docker stop sends SIGTERM: finish the current message and disconnect cleanly.
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: service.stop.set())
        code = service.run()
        if code:
            sys.exit(code)  # compose restarts the service; the broker redelivers what we didn't acknowledge
