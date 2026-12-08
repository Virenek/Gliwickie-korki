"""Wczytywanie i walidacja `config.yaml`."""

from __future__ import annotations

from datetime import datetime, time
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Point(_Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    def as_waze(self) -> str:
        return f"{self.lat},{self.lon}"


class TimeWindow(_Strict):
    """Okno czasowe [from, to). Jeśli `to` < `from`, okno przechodzi przez północ."""

    from_: time = Field(alias="from")
    to: time

    @field_validator("from_", "to", mode="before")
    @classmethod
    def _parse_hhmm(cls, v: object) -> object:
        if isinstance(v, str):
            return datetime.strptime(v, "%H:%M").time()
        return v

    def contains(self, t: time) -> bool:
        if self.from_ <= self.to:
            return self.from_ <= t < self.to
        return t >= self.from_ or t < self.to


class Route(_Strict):
    id: str
    name: str
    origin: Point
    destination: Point


class Segment(Route):
    camera_id: str | None = None


class Zone(_Strict):
    id: str
    name: str
    polygon: list[tuple[float, float]] = Field(min_length=3)


class Camera(_Strict):
    id: str
    name: str
    its_cam_id: int
    zones: list[Zone] = []


class Intervals(_Strict):
    intense: int = Field(gt=0)
    normal: int | None = Field(default=None, gt=0)  # None = wyłączone poza oknem intensywnym


class Schedule(_Strict):
    active_days: list[Weekday] = ["mon", "tue", "wed", "thu", "fri"]
    intense_window: TimeWindow = TimeWindow(**{"from": "06:00", "to": "09:00"})
    night: TimeWindow = TimeWindow(**{"from": "22:00", "to": "05:00"})
    travel_time_interval_s: Intervals = Intervals(intense=120, normal=900)
    snapshot_interval_s: Intervals = Intervals(intense=60, normal=None)


class Detection(_Strict):
    model: str = "yolo11n.onnx"
    classes: list[str] = ["car", "motorcycle", "bus", "truck"]
    min_confidence: float = 0.35
    min_brightness: float = 40


class Retention(_Strict):
    snapshots_dir: Path = Path("data/snapshots")
    snapshots_max_per_camera: int = Field(default=30, gt=0)
    snapshots_days: int = Field(default=3, gt=0)
    metrics_days: int = Field(default=365, gt=0)


class ViewCheck(_Strict):
    reference_dir: Path = Path("data/reference")
    min_ssim: float = Field(default=0.25, ge=0, le=1)  # skalibrować na porannych klatkach (dzień/noc)


class Storage(_Strict):
    db_path: Path = Path("data/korki.db")


class Config(_Strict):
    timezone: str = "Europe/Warsaw"
    route: Route
    segments: list[Segment] = []
    cameras: list[Camera] = []
    schedule: Schedule = Schedule()
    detection: Detection = Detection()
    retention: Retention = Retention()
    view_check: ViewCheck = ViewCheck()
    storage: Storage = Storage()
    user_agent: str = "korki-gliwice/0.1 (projekt prywatny)"

    @field_validator("timezone")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        ZoneInfo(v)
        return v

    @model_validator(mode="after")
    def _check_refs(self) -> Config:
        cam_ids = [c.id for c in self.cameras]
        if len(cam_ids) != len(set(cam_ids)):
            raise ValueError("powtórzone id kamery w `cameras`")
        seg_ids = [s.id for s in self.segments]
        if len(seg_ids) != len(set(seg_ids)) or self.route.id in seg_ids:
            raise ValueError("id trasy i odcinków muszą być unikalne")
        for s in self.segments:
            if s.camera_id is not None and s.camera_id not in cam_ids:
                raise ValueError(f"odcinek {s.id!r} wskazuje nieznaną kamerę {s.camera_id!r}")
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return Config.model_validate(raw)
