from __future__ import annotations

import os

from app.collector.snapshots import enforce_retention
from app.db import Snapshot, TravelTime, connect, insert_snapshot, insert_travel_time, prune_metrics

NOW = 1_800_000_000.0
DAY = 86400


def _touch(path, age_s):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    os.utime(path, (NOW - age_s, NOW - age_s))


def test_removes_files_older_than_days(tmp_path):
    _touch(tmp_path / "cam-a" / "old.jpg", 4 * DAY)
    _touch(tmp_path / "cam-a" / "new.jpg", 60)
    assert enforce_retention(tmp_path, max_per_camera=30, max_age_days=3, now=NOW) == 1
    assert [f.name for f in (tmp_path / "cam-a").iterdir()] == ["new.jpg"]


def test_keeps_only_newest_per_camera(tmp_path):
    for i in range(5):
        _touch(tmp_path / "cam-a" / f"{i}.jpg", i * 300)
    _touch(tmp_path / "cam-b" / "x.jpg", 10)
    assert enforce_retention(tmp_path, max_per_camera=2, max_age_days=3, now=NOW) == 3
    assert sorted(f.name for f in (tmp_path / "cam-a").iterdir()) == ["0.jpg", "1.jpg"]
    assert (tmp_path / "cam-b" / "x.jpg").exists()


def test_missing_dir_is_noop(tmp_path):
    assert enforce_retention(tmp_path / "nope", 30, 3, now=NOW) == 0


def test_prune_metrics():
    conn = connect(":memory:")
    insert_travel_time(conn, TravelTime(100, "r", "route", 10.0, 5.0, True))
    insert_travel_time(conn, TravelTime(200, "r", "route", 11.0, 5.0, True))
    insert_snapshot(conn, Snapshot(100, "c", 1, None, None, None, None, True))
    assert prune_metrics(conn, older_than_ts=150) == 2
    assert conn.execute("SELECT COUNT(*) FROM travel_time").fetchone()[0] == 1
