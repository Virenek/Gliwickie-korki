"""Harmonogram zbierania danych.

`Planner` to czysta logika „co jest teraz do zrobienia” (testowana na sztucznym zegarze).
`Collector` co `TICK_S` sekund pyta planner i uruchamia zaległe zadania po kolei,
więc naraz działa najwyżej jedno pobieranie.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.collector.snapshots import ItsClient, collect_snapshots, enforce_retention
from app.collector.waze import collect_travel_times
from app.config import WEEKDAYS, Config, Intervals
from app.db import prune_metrics

log = logging.getLogger(__name__)

TICK_S = 10
TRAVEL = "travel_times"
SNAPSHOTS = "snapshots"
MAINTENANCE = "maintenance"
MAINTENANCE_INTERVAL_S = 600


class Planner:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.last_run: dict[str, datetime] = {}

    def interval_s(self, task: str, now: datetime) -> int | None:
        """Odstęp dla zadania w chwili `now` (aware). None = zadanie teraz wyłączone."""
        if task == MAINTENANCE:
            return MAINTENANCE_INTERVAL_S
        sched = self.cfg.schedule
        local = now.astimezone(self.cfg.tz)
        if WEEKDAYS[local.weekday()] not in sched.active_days:
            return None
        if sched.night.contains(local.time()):
            return None
        intervals: Intervals = sched.travel_time_interval_s if task == TRAVEL else sched.snapshot_interval_s
        if task == SNAPSHOTS and not self.cfg.cameras:
            return None
        return intervals.intense if sched.intense_window.contains(local.time()) else intervals.normal

    def due(self, now: datetime) -> list[str]:
        tasks = []
        for task in (TRAVEL, SNAPSHOTS, MAINTENANCE):
            interval = self.interval_s(task, now)
            if interval is None:
                continue
            last = self.last_run.get(task)
            # tolerancja pół taktu: drgania zegara schedulera nie przesuwają odczytu o cały takt
            if last is None or (now - last).total_seconds() >= interval - TICK_S / 2:
                tasks.append(task)
        return tasks

    def mark_run(self, task: str, now: datetime) -> None:
        self.last_run[task] = now


class Collector:
    def __init__(
        self,
        cfg: Config,
        conn: sqlite3.Connection,
        its: ItsClient,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.cfg = cfg
        self.conn = conn
        self.its = its
        self.clock = clock
        self.planner = Planner(cfg)
        self._handlers: dict[str, Callable[[int], Awaitable[object]]] = {
            TRAVEL: lambda ts: collect_travel_times(cfg, conn, ts),
            SNAPSHOTS: lambda ts: collect_snapshots(cfg, conn, its, ts),
            MAINTENANCE: self._maintenance,
        }

    async def tick(self) -> list[str]:
        now = self.clock()
        ran = []
        for task in self.planner.due(now):
            self.planner.mark_run(task, now)  # przed wykonaniem: błąd nie powoduje pętli ponowień co tick
            try:
                await self._handlers[task](int(now.timestamp()))
                ran.append(task)
            except Exception:  # noqa: BLE001 — scheduler nie może się zatrzymać
                log.exception("task failed", extra={"task": task})
        return ran

    async def _maintenance(self, now_ts: int) -> None:
        r = self.cfg.retention
        removed = enforce_retention(r.snapshots_dir, r.snapshots_max_per_camera, r.snapshots_days)
        pruned = prune_metrics(self.conn, now_ts - r.metrics_days * 86400)
        if removed or pruned:
            log.info("maintenance", extra={"snapshots_removed": removed, "rows_pruned": pruned})

    def start(self) -> AsyncIOScheduler:
        sched = AsyncIOScheduler(timezone=timezone.utc)
        sched.add_job(
            self.tick, "interval", seconds=TICK_S, max_instances=1, coalesce=True,
            next_run_time=datetime.now(timezone.utc),
        )
        sched.start()
        return sched
