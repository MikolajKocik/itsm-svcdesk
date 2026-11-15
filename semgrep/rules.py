# ai-generated: 100% - test cases for semgrep/rules.yml written with Gemini (CI-SPEC.md P-31)
import time
from datetime import datetime, timezone


def bad_default_clock(x_test_clock):
    # ruleid: svcdesk-deprecated-utcnow
    return x_test_clock if x_test_clock else datetime.utcnow()


def good_default_clock(x_test_clock):
    # ok: svcdesk-deprecated-utcnow
    return x_test_clock if x_test_clock else datetime.now(timezone.utc)


async def bad_latency_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    # ruleid: svcdesk-wallclock-duration-measurement
    process_time = time.time() - start_time
    return response, process_time


async def good_latency_middleware(request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    # ok: svcdesk-wallclock-duration-measurement
    process_time = time.perf_counter() - start_time
    return response, process_time


def current_epoch_timestamp():
    # ok: svcdesk-wallclock-duration-measurement
    now = time.time()
    return now
