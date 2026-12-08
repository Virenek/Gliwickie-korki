"""SQLite: schemat i zapisy. Czasy jako sekundy epoki UTC (int)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS travel_time (
    id INTEGER PRIMARY KEY,
    ts INTEGER NOT NULL,
    route_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('route', 'segment')),
    duration_min REAL,
    distance_km REAL,
    ok INTEGER NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_travel_time_route_ts ON travel_time (route_id, ts);

CREATE TABLE IF NOT EXISTS snapshot (
    id INTEGER PRIMARY KEY,
    ts INTEGER NOT NULL,
    camera_id TEXT NOT NULL,
    its_snapshot_id INTEGER,
    path TEXT,
    brightness REAL,
    phash TEXT,
    view_ok INTEGER,
    ok INTEGER NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_snapshot_camera_ts ON snapshot (camera_id, ts);

CREATE TABLE IF NOT EXISTS zone_count (
    id INTEGER PRIMARY KEY,
    ts INTEGER NOT NULL,
    camera_id TEXT NOT NULL,
    zone_id TEXT NOT NULL,
    count INTEGER NOT NULL,
    mean_conf REAL,
    quality TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_zone_count_cam_zone_ts ON zone_count (camera_id, zone_id, ts);

CREATE TABLE IF NOT EXISTS alert (
    id INTEGER PRIMARY KEY,
    ts INTEGER NOT NULL,
    trigger_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    value REAL,
    baseline REAL,
    message TEXT,
    sent_ok INTEGER
);

CREATE TABLE IF NOT EXISTS push_subscription (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class TravelTime:
    ts: int
    route_id: str
    kind: str
    duration_min: float | None
    distance_km: float | None
    ok: bool
    error: str | None = None


@dataclass(frozen=True)
class Snapshot:
    ts: int
    camera_id: str
    its_snapshot_id: int | None
    path: str | None
    brightness: float | None
    phash: str | None
    view_ok: bool | None
    ok: bool
    error: str | None = None


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    return conn


def insert_travel_time(conn: sqlite3.Connection, t: TravelTime) -> None:
    conn.execute(
        "INSERT INTO travel_time (ts, route_id, kind, duration_min, distance_km, ok, error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (t.ts, t.route_id, t.kind, t.duration_min, t.distance_km, int(t.ok), t.error),
    )


def insert_snapshot(conn: sqlite3.Connection, s: Snapshot) -> None:
    conn.execute(
        "INSERT INTO snapshot (ts, camera_id, its_snapshot_id, path, brightness, phash, view_ok, ok, error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            s.ts, s.camera_id, s.its_snapshot_id, s.path, s.brightness, s.phash,
            None if s.view_ok is None else int(s.view_ok), int(s.ok), s.error,
        ),
    )


def last_its_snapshot_id(conn: sqlite3.Connection, camera_id: str) -> int | None:
    row = conn.execute(
        "SELECT its_snapshot_id FROM snapshot WHERE camera_id = ? AND ok = 1"
        " ORDER BY ts DESC, id DESC LIMIT 1",
        (camera_id,),
    ).fetchone()
    return row[0] if row else None


def prune_metrics(conn: sqlite3.Connection, older_than_ts: int) -> int:
    n = 0
    for table in ("travel_time", "snapshot", "zone_count", "alert"):
        n += conn.execute(f"DELETE FROM {table} WHERE ts < ?", (older_than_ts,)).rowcount
    return n
