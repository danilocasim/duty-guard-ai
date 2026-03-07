"""Application metrics collection middleware (T074).

Collects request latency, counts, and domain-specific metrics.
Exposes a GET /metrics endpoint with Prometheus-compatible text output.
"""

from __future__ import annotations

import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response


class _MetricsStore:
    """In-process metrics aggregator (thread-safe enough for single-worker async)."""

    def __init__(self) -> None:
        self.request_count: dict[str, int] = defaultdict(int)
        self.request_latency_sum: dict[str, float] = defaultdict(float)
        self.request_latency_max: dict[str, float] = defaultdict(float)
        self.counters: dict[str, int] = defaultdict(int)
        self.gauges: dict[str, float] = {}
        self.histograms: dict[str, list[float]] = defaultdict(list)

    def record_request(self, method: str, path: str, status: int, duration_s: float) -> None:
        key = f"{method} {_normalise_path(path)} {status}"
        self.request_count[key] += 1
        self.request_latency_sum[key] += duration_s
        if duration_s > self.request_latency_max[key]:
            self.request_latency_max[key] = duration_s

    def inc_counter(self, name: str, amount: int = 1) -> None:
        self.counters[name] += amount

    def set_gauge(self, name: str, value: float) -> None:
        self.gauges[name] = value

    def record_histogram(self, name: str, value: float) -> None:
        bucket = self.histograms[name]
        bucket.append(value)
        # Keep only last 1000 samples
        if len(bucket) > 1000:
            self.histograms[name] = bucket[-1000:]

    def render(self) -> str:
        lines: list[str] = []
        lines.append("# HELP http_requests_total Total HTTP requests")
        lines.append("# TYPE http_requests_total counter")
        for key, count in sorted(self.request_count.items()):
            parts = key.rsplit(" ", 2)
            method, path, status = parts[0], parts[1], parts[2]
            lines.append(
                f'http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
            )

        lines.append("# HELP http_request_duration_seconds HTTP request latency sum")
        lines.append("# TYPE http_request_duration_seconds counter")
        for key, total in sorted(self.request_latency_sum.items()):
            parts = key.rsplit(" ", 2)
            method, path, status = parts[0], parts[1], parts[2]
            lines.append(
                f'http_request_duration_seconds_sum{{method="{method}",path="{path}",status="{status}"}} {total:.4f}'
            )

        lines.append("# HELP http_request_duration_seconds_max HTTP request max latency")
        lines.append("# TYPE http_request_duration_seconds_max gauge")
        for key, mx in sorted(self.request_latency_max.items()):
            parts = key.rsplit(" ", 2)
            method, path, status = parts[0], parts[1], parts[2]
            lines.append(
                f'http_request_duration_seconds_max{{method="{method}",path="{path}",status="{status}"}} {mx:.4f}'
            )

        # Domain counters
        if self.counters:
            lines.append("# HELP app_counter Application counters")
            lines.append("# TYPE app_counter counter")
            for name, value in sorted(self.counters.items()):
                lines.append(f'app_counter{{name="{name}"}} {value}')

        # Domain gauges
        if self.gauges:
            lines.append("# HELP app_gauge Application gauges")
            lines.append("# TYPE app_gauge gauge")
            for name, value in sorted(self.gauges.items()):
                lines.append(f'app_gauge{{name="{name}"}} {value:.4f}')

        # Domain histograms (summary stats)
        if self.histograms:
            lines.append("# HELP app_histogram Application histogram stats")
            lines.append("# TYPE app_histogram summary")
            for name, samples in sorted(self.histograms.items()):
                if samples:
                    sorted_s = sorted(samples)
                    count = len(sorted_s)
                    total = sum(sorted_s)
                    p50 = sorted_s[int(count * 0.5)]
                    p95 = sorted_s[int(count * 0.95)] if count > 1 else sorted_s[0]
                    p99 = sorted_s[int(count * 0.99)] if count > 1 else sorted_s[0]
                    lines.append(f'app_histogram{{name="{name}",quantile="0.5"}} {p50:.4f}')
                    lines.append(f'app_histogram{{name="{name}",quantile="0.95"}} {p95:.4f}')
                    lines.append(f'app_histogram{{name="{name}",quantile="0.99"}} {p99:.4f}')
                    lines.append(f'app_histogram_count{{name="{name}"}} {count}')
                    lines.append(f'app_histogram_sum{{name="{name}"}} {total:.4f}')

        return "\n".join(lines) + "\n"


# Singleton
metrics = _MetricsStore()


def _normalise_path(path: str) -> str:
    """Replace UUIDs and numeric IDs in paths with placeholders."""
    import re

    path = re.sub(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        "{id}",
        path,
    )
    path = re.sub(r"/\d+(?=/|$)", "/{id}", path)
    return path


class MetricsMiddleware(BaseHTTPMiddleware):
    """Records request count and latency for every HTTP request."""

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip metrics endpoint itself
        if request.url.path == "/metrics":
            return await call_next(request)

        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start

        metrics.record_request(
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_s=duration,
        )
        return response


async def metrics_endpoint(request: Request) -> PlainTextResponse:
    """GET /metrics — Prometheus-compatible text exposition."""
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")
