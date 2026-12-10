"""Plain-text HTTP responses for the lab queue."""

import json
import os
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter

from app.queue import join, take


class QueueUnavailable(Exception):
    """The backend cannot complete an operation."""


class QueueServer(ThreadingHTTPServer):
    request_queue_size = 512
    daemon_threads = True


def serve(host: str, port: int, data_dir: str) -> None:
    path = Path(data_dir) / "queue.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    serve_http(host, port, partial(join, path), partial(take, path))


def serve_http(host, port, join_queue, take_queue, *, check_health=None, metrics=None):
    class Handler(BaseHTTPRequestHandler):
        def handle_one_request(self) -> None:
            if metrics is None:
                super().handle_one_request()
                return
            self.response_status = None
            self.path = ""
            start = perf_counter()
            try:
                super().handle_one_request()
            finally:
                if self.response_status is not None and self.path != "/metrics":
                    metrics.observe_http(
                        self.path, self.command, self.response_status, perf_counter() - start
                    )

        def send_response(self, code, message=None) -> None:
            self.response_status = code
            super().send_response(code, message)

        def reply_bytes(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def reply(self, status: int, text: str) -> None:
            self.reply_bytes(status, text.encode("utf-8"), "text/plain; charset=utf-8")

        def do_GET(self) -> None:
            if self.path == "/health":
                try:
                    if check_health is not None:
                        check_health()
                except QueueUnavailable:
                    self.reply(503, "queue unavailable")
                else:
                    self.reply(200, "ok")
            elif self.path == "/metrics" and metrics is not None:
                self.reply_bytes(200, metrics.render(), metrics.content_type)
            else:
                self.reply(404, "not found")

        def do_POST(self) -> None:
            if self.path == "/join":
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if size < 1 or size > 4096:
                        raise ValueError("invalid body length")
                    payload = json.loads(self.rfile.read(size))
                    if not isinstance(payload, dict):
                        raise TypeError("expected object")
                    ticket = join_queue(payload.get("name"))
                except (ValueError, TypeError, UnicodeError):
                    self.reply(400, "invalid name")
                except QueueUnavailable:
                    self.reply(503, "queue unavailable")
                else:
                    self.reply(200, str(ticket))
            elif self.path == "/next":
                try:
                    name = take_queue()
                except LookupError:
                    self.reply(404, "empty")
                except QueueUnavailable:
                    self.reply(503, "queue unavailable")
                else:
                    self.reply(200, name)
            else:
                self.reply(404, "not found")

    with QueueServer((host, port), Handler) as server:
        server.serve_forever()


def main() -> None:
    serve("0.0.0.0", int(os.environ.get("PORT", "8000")), os.environ.get("DATA_DIR", "/data"))


if __name__ == "__main__":
    main()
