"""PostgreSQL implementation of the shared queue."""

import os
from contextlib import contextmanager
from threading import BoundedSemaphore

import psycopg

from app.queue import validated_name
from app.server import QueueUnavailable


class PostgresQueue:
    def __init__(self, metrics):
        self.metrics = metrics
        self.slots = BoundedSemaphore(12)
        self.settings = {
            "host": os.environ["PGHOST"],
            "port": os.environ["PGPORT"],
            "dbname": os.environ["PGDATABASE"],
            "user": os.environ["PGUSER"],
            "password": os.environ["PGPASSWORD"],
            "connect_timeout": 2,
            "options": "-c statement_timeout=4000",
        }

    @contextmanager
    def transaction(self, operation):
        with self.metrics.db_time(operation):
            try:
                with self.slots, psycopg.connect(**self.settings) as conn:
                    conn.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
                    yield conn
            except psycopg.Error as error:
                raise QueueUnavailable from error

    def join(self, name):
        name_bytes = validated_name(name).encode("utf-8")
        with self.transaction("join") as conn:
            conn.execute("SELECT pg_advisory_xact_lock(1)")
            conn.execute("INSERT INTO queue_entries (name) VALUES (%s)", (name_bytes,))
            return conn.execute("SELECT count(*) FROM queue_entries").fetchone()[0]

    def take(self):
        with self.transaction("take") as conn:
            conn.execute("SELECT pg_advisory_xact_lock(1)")
            row = conn.execute(
                "DELETE FROM queue_entries WHERE id = "
                "(SELECT id FROM queue_entries ORDER BY id LIMIT 1) RETURNING name"
            ).fetchone()
        if row is None:
            raise LookupError("empty")
        return row[0].decode("utf-8")

    def length(self):
        with self.transaction("length") as conn:
            return conn.execute("SELECT count(*) FROM queue_entries").fetchone()[0]

    def health(self):
        with self.transaction("health") as conn:
            conn.execute("SELECT 1")
