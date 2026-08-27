"""Lightweight request instrumentation feeding the admin monitoring dashboard."""

from __future__ import annotations

import time
from collections import deque
from threading import Lock

#: Rolling window of recent API request timings. Kept in process memory on
#: purpose: this is a liveness signal for the admin dashboard, not an audit
#: record (ActivityLog is the durable one). A deque with a hard cap means the
#: window can never grow without bound.
_RECENT_REQUESTS: deque[dict] = deque(maxlen=500)
_LOCK = Lock()


def record_request(path: str, method: str, status_code: int, duration_ms: float) -> None:
    with _LOCK:
        _RECENT_REQUESTS.append(
            {
                "path": path,
                "method": method,
                "status_code": status_code,
                "duration_ms": round(duration_ms, 2),
            }
        )


def recent_requests() -> list[dict]:
    with _LOCK:
        return list(_RECENT_REQUESTS)


def request_stats() -> dict:
    """Summarise the rolling window for the admin metrics endpoint."""
    samples = recent_requests()
    if not samples:
        return {
            "sample_size": 0,
            "avg_duration_ms": 0.0,
            "p95_duration_ms": 0.0,
            "error_rate": 0.0,
        }

    durations = sorted(entry["duration_ms"] for entry in samples)
    errors = sum(1 for entry in samples if entry["status_code"] >= 500)
    p95_index = max(int(len(durations) * 0.95) - 1, 0)

    return {
        "sample_size": len(samples),
        "avg_duration_ms": round(sum(durations) / len(durations), 2),
        "p95_duration_ms": round(durations[p95_index], 2),
        "error_rate": round(errors / len(samples), 4),
    }


class RequestTimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)

        started = time.perf_counter()
        response = self.get_response(request)
        duration_ms = (time.perf_counter() - started) * 1_000.0

        record_request(request.path, request.method, response.status_code, duration_ms)
        response["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
        return response
