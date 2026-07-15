"""Toolchain check: docker + testcontainers + psycopg can talk to Postgres.
Deleted once the real store tests exercise the same path."""

from testcontainers.postgres import PostgresContainer

import psycopg


def test_testcontainers_postgres_roundtrip():
    with PostgresContainer("postgres:16-alpine") as pg:
        with psycopg.connect(pg.get_connection_url(driver=None)) as conn:
            got = conn.execute("SELECT 1").fetchone()
    assert got == (1,)
