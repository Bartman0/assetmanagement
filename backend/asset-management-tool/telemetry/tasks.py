from celery import shared_task


@shared_task(name='telemetry.process_reading', ignore_result=True)
def process_reading(reading_id):
    """Check a newly stored reading against the alert rules.

    The ingest service enqueues this for every reading it stores. The alert
    rules arrive in phase 3 (docs/plan-mqtt-ingestion.md); until then it does nothing.
    """
