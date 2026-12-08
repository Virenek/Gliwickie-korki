from __future__ import annotations

from dataclasses import dataclass

from app.collector.waze import collect_travel_times
from app.db import connect


@dataclass
class R:
    duration: float
    distance: float


class FakeCalc:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def calc_routes(self, start, end, *, alternatives=1):
        self.calls.append((start, end, alternatives))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


async def no_sleep(_):
    pass


async def test_route_takes_fastest_alternative_and_segments(cfg):
    conn = connect(":memory:")
    calc = FakeCalc([[R(16.4, 15.4), R(15.3, 11.3)], [R(1.8, 0.9)]])
    rows = await collect_travel_times(cfg, conn, 1000, lambda: calc, no_sleep)
    assert [(r.route_id, r.kind, r.duration_min, r.ok) for r in rows] == [
        ("dom-praca", "route", 15.3, True),
        ("seg-1", "segment", 1.8, True),
    ]
    assert calc.calls[0] == ("50.0,18.0", "50.1,18.1", 3)
    assert calc.calls[1][2] == 1


async def test_retries_once_then_succeeds(cfg):
    conn = connect(":memory:")
    calc = FakeCalc([RuntimeError("blip"), [R(15.0, 11.0)], [R(1.8, 0.9)]])
    rows = await collect_travel_times(cfg, conn, 1000, lambda: calc, no_sleep)
    assert rows[0].ok and rows[0].duration_min == 15.0


async def test_two_failures_recorded_and_others_continue(cfg):
    conn = connect(":memory:")
    calc = FakeCalc([RuntimeError("a"), RuntimeError("b"), [R(1.8, 0.9)]])
    rows = await collect_travel_times(cfg, conn, 1000, lambda: calc, no_sleep)
    assert not rows[0].ok and "b" in rows[0].error
    assert rows[1].ok
    stored = conn.execute("SELECT ok, error FROM travel_time ORDER BY id").fetchall()
    assert [tuple(r) for r in stored][0][0] == 0
