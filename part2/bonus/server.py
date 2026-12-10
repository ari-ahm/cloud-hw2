"""Entry point for the PostgreSQL and Prometheus queue image."""

import os

from app.server import serve_http
from bonus.database import PostgresQueue
from bonus.metrics import Metrics


def main():
    metrics = Metrics()
    queue = PostgresQueue(metrics)
    metrics.observe_queue(queue.length)
    serve_http(
        "0.0.0.0", int(os.environ.get("PORT", "8000")), queue.join, queue.take,
        check_health=queue.health, metrics=metrics,
    )


if __name__ == "__main__":
    main()
