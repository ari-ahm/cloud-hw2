"""Prometheus instrumentation for one queue replica."""

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

from app.server import QueueUnavailable

BUCKETS = (.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5, 10)
ROUTES = {"/health", "/join", "/next"}
METHODS = {"GET", "POST", "HEAD", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"}


class Metrics:
    content_type = CONTENT_TYPE_LATEST

    def __init__(self):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "http_requests_total", "HTTP responses by route, method, and status.",
            ("route", "method", "status"), registry=self.registry,
        )
        self.http_duration = Histogram(
            "http_request_duration_seconds", "Time spent serving an HTTP request.",
            ("route", "method", "status"), buckets=BUCKETS, registry=self.registry,
        )
        self.errors = Counter(
            "http_errors_total", "HTTP responses with status 4xx or 5xx.",
            ("route", "method", "status"), registry=self.registry,
        )
        self.db_duration = Histogram(
            "queue_db_operation_duration_seconds", "Time spent on one database operation.",
            ("operation",), buckets=BUCKETS, registry=self.registry,
        )
        self.queue_length = Gauge(
            "queue_length", "Current length of the shared PostgreSQL queue.", registry=self.registry,
        )

    def observe_http(self, path, method, status, seconds):
        labels = (path if path in ROUTES else "unknown",
                  method if method in METHODS else "OTHER", str(status))
        self.requests.labels(*labels).inc()
        self.http_duration.labels(*labels).observe(seconds)
        if status >= 400:
            self.errors.labels(*labels).inc()

    def db_time(self, operation):
        return self.db_duration.labels(operation).time()

    def observe_queue(self, length):
        def read_length():
            try:
                return length()
            except QueueUnavailable:
                return float("nan")

        self.queue_length.set_function(read_length)

    def render(self):
        return generate_latest(self.registry)
