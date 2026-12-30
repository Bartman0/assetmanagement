from django.http import Http404
from rest_framework import exceptions
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    """DRF's exception handler, but a 404 keeps the plain "Not found." text.

    Since DRF 3.15 a Django Http404 passes its own message on, such as "No
    WaterScheme matches the given query." The Android app and the React
    frontend got "Not found." before the upgrade to DRF 3.18; keep it that way.
    """
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    return drf_exception_handler(exc, context)
