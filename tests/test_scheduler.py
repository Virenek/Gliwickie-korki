from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.collector.scheduler import MAINTENANCE, SNAPSHOTS, TRAVEL, Collector, Planner
from app.db import connect

WAW = ZoneInfo("Europe/Warsaw")


def at(y, m, d, hh, mm, ss=0) -> datetime:
    return datetime(y, m, d, hh, mm, ss, tzinfo=WAW)


# 2026-12-09 to środa, 2026-12-12 to sobota
def test_intervals_in_intense_window(cfg):
    p = Planner(cfg)
    assert p.interval_s(TRAVEL, at(2026, 12, 9, 7, 0)) == 120
    assert p.interval_s(SNAPSHOTS, at(2026, 12, 9, 7, 0)) == 60


def test_intervals_outside_intense_window(cfg):
    p = Planner(cfg)
    assert p.interval_s(TRAVEL, at(2026, 12, 9, 12, 0)) == 900
    assert p.interval_s(SNAPSHOTS, at(2026, 12, 9, 12, 0)) is None  # ITS tylko 6–9


def test_nothing_on_weekend_and_at_night(cfg):
    p = Planner(cfg)
    for t in (at(2026, 12, 12, 7, 0), at(2026, 12, 9, 23, 0), at(2026, 12, 9, 4, 30)):
        assert p.interval_s(TRAVEL, t) is None
        assert p.interval_s(SNAPSHOTS, t) is None
    assert p.interval_s(MAINTENANCE, at(2026, 12, 12, 7, 0)) == 600


def test_window_edges_use_local_time(cfg):
    p = Planner(cfg)
    utc_0659_local = at(2026, 12, 9, 5, 59).astimezone(timezone.utc)
    assert p.interval_s(SNAPSHOTS, utc_0659_local) is None
    assert p.interval_s(SNAPSHOTS, at(2026, 12, 9, 6, 0).astimezone(timezone.utc)) == 60
    assert p.interval_s(SNAPSHOTS, at(2026, 12, 9, 9, 0)) is None


def test_due_with_fake_clock(cfg):
    p = Planner(cfg)
    now = at(2026, 12, 9, 6, 58)
    runs = {TRAVEL: 0, SNAPSHOTS: 0}
    end = at(2026, 12, 9, 7, 10)
    while now < end:
        for task in p.due(now):
            p.mark_run(task, now)
            if task in runs:
                runs[task] += 1
        now += timedelta(seconds=10)
    assert runs[TRAVEL] == 6  # 6:58, 7:00, ..., 7:08 co 120 s
    assert runs[SNAPSHOTS] == 12  # co 60 s przez 12 min


def test_interval_switch_from_normal_to_intense(cfg):
    p = Planner(cfg)
    p.mark_run(TRAVEL, at(2026, 12, 9, 5, 50))
    assert TRAVEL not in p.due(at(2026, 12, 9, 5, 55))  # normal: 900 s
    assert TRAVEL in p.due(at(2026, 12, 9, 6, 0))  # intense: 120 s, minęło 600 s


async def test_collector_tick_survives_failing_task(cfg):
    conn = connect(":memory:")
    now = at(2026, 12, 9, 7, 0)
    c = Collector(cfg, conn, its=None, clock=lambda: now)  # type: ignore[arg-type]
    calls = []

    async def boom(ts):
        calls.append(("travel", ts))
        raise RuntimeError("waze down")

    async def ok(ts):
        calls.append(("snap", ts))

    c._handlers = {TRAVEL: boom, SNAPSHOTS: ok, MAINTENANCE: ok}
    ran = await c.tick()
    assert ran == [SNAPSHOTS, MAINTENANCE]
    assert ("travel", int(now.timestamp())) in calls
    assert await c.tick() == []  # ten sam czas: nic nie jest zaległe, także nieudany TRAVEL


def test_tick_jitter_does_not_skip_a_tick(cfg):
    p = Planner(cfg)
    t0 = at(2026, 12, 9, 7, 0, 0)
    p.mark_run(TRAVEL, t0 + timedelta(milliseconds=50))
    assert TRAVEL in p.due(t0 + timedelta(seconds=120))  # 119,95 s po ostatnim odczycie
    assert TRAVEL not in p.due(t0 + timedelta(seconds=110))
