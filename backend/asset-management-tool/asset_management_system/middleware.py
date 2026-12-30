"""Reject Bikram Sambat dates sent by app versions from before the switch to Gregorian dates.

All dates in the API are Gregorian now (docs/plan-remove-nepali-calendar.md). An app that
logged in before the switch may still have the Nepali calendar cached and send a BS date
such as 2082-09-15. Stored as is, that would be a Gregorian date 56 years in the future.
BS years are around 2082 and real dates in this application are far before 2060, so any
date (or `year` parameter) from 2060 onwards is answered with a 400.

Remove this in step 4 of the plan, together with the other compatibility code.
"""
import json
import re

from django.http import JsonResponse

FIRST_BS_YEAR = 2060
DATE = re.compile(r'^\s*(\d{4})-\d{1,2}(-\d{1,2})?')
# A computed maintenance date can lie far ahead; it is always sent together with
# apply_date, which is checked.
EXEMPT_KEYS = {'next_action'}
MESSAGE = ('Dates must be Gregorian (A.D.). This app version still uses the Nepali '
           'calendar: please update the app, then log out and log in again.')


def _bs_year(key, value):
    if key in EXEMPT_KEYS or not isinstance(value, str):
        return False
    if key == 'year' and value.strip().isdigit():
        return int(value) >= FIRST_BS_YEAR
    match = DATE.match(value)
    return bool(match) and int(match.group(1)) >= FIRST_BS_YEAR


def _walk(data, key=None):
    """Yield (key, value) for every leaf of a parsed JSON body."""
    if isinstance(data, dict):
        for k, v in data.items():
            yield from _walk(v, k)
    elif isinstance(data, list):
        for v in data:
            yield from _walk(v, key)
    else:
        yield key, data


class RejectBikramSambatDatesMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/api/') and self._has_bs_date(request):
            return JsonResponse({'error': [MESSAGE]}, status=400)
        return self.get_response(request)

    def _has_bs_date(self, request):
        if any(_bs_year(k, v) for k, values in request.GET.lists() for v in values):
            return True
        if request.method not in ('POST', 'PUT', 'PATCH'):
            return False
        content_type = request.content_type or ''
        if content_type == 'application/json':
            try:
                body = json.loads(request.body or b'null')
            except Exception:
                return False  # unreadable or too large: let the view answer
            return any(_bs_year(k, v) for k, v in _walk(body))
        if content_type in ('multipart/form-data', 'application/x-www-form-urlencoded'):
            # DRF reuses request.POST when the stream was already read here.
            try:
                return any(_bs_year(k, v) for k, values in request.POST.lists() for v in values)
            except Exception:
                return False
        return False
