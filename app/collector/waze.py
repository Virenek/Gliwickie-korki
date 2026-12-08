"""Czasy przejazdu z Waze (nieoficjalnie, przez `pywaze`)."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from typing import Protocol

from pywaze import route_calculator

from app.config import Config, Route
from app.db import TravelTime, insert_travel_time

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
BACKOFF_S = 5.0
ROUTE_ALTERNATIVES = 3


class RouteResult(Protocol):
    duration: float  # minuty
    distance: float  # km


class RouteCalculator(Protocol):
    async def calc_routes(self, start: str, end: str, *, alternatives: int = 1) -> list[RouteResult]: ...


CalculatorFactory = Callable[[], RouteCalculator]


def default_calculator() -> RouteCalculator:
    return route_calculator.WazeRouteCalculator(region="EU", timeout=30)


async def fetch_fastest(
    calc: RouteCalculator,
    route: Route,
    alternatives: int,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> RouteResult:
    """Najszybszy wariant; najwyżej MAX_ATTEMPTS prób z rosnącym odstępem."""
    last_exc: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            results = await calc.calc_routes(
                route.origin.as_waze(), route.destination.as_waze(), alternatives=alternatives
            )
            if not results:
                raise ValueError("Waze nie zwrócił żadnej trasy")
            return min(results, key=lambda r: r.duration)
        except Exception as exc:  # noqa: BLE001 — każdy błąd źródła zapisujemy jako ok=false
            last_exc = exc
            log.warning("waze attempt failed", extra={"route_id": route.id, "attempt": attempt, "error": repr(exc)})
            if attempt < MAX_ATTEMPTS:
                await sleep(BACKOFF_S * attempt)
    assert last_exc is not None
    raise last_exc


async def collect_travel_times(
    cfg: Config,
    conn: sqlite3.Connection,
    now_ts: int,
    calculator_factory: CalculatorFactory = default_calculator,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> list[TravelTime]:
    """Jeden odczyt trasy i wszystkich odcinków. Błędy zapisuje, nie rzuca."""
    calc = calculator_factory()
    jobs: list[tuple[Route, str, int]] = [(cfg.route, "route", ROUTE_ALTERNATIVES)]
    jobs += [(s, "segment", 1) for s in cfg.segments]
    rows: list[TravelTime] = []
    for route, kind, alternatives in jobs:
        try:
            r = await fetch_fastest(calc, route, alternatives, sleep)
            row = TravelTime(now_ts, route.id, kind, round(r.duration, 2), round(r.distance, 3), True)
        except Exception as exc:  # noqa: BLE001
            row = TravelTime(now_ts, route.id, kind, None, None, False, repr(exc)[:500])
        insert_travel_time(conn, row)
        rows.append(row)
        log.info(
            "travel_time",
            extra={"route_id": row.route_id, "kind": kind, "duration_min": row.duration_min, "ok": row.ok},
        )
    return rows
