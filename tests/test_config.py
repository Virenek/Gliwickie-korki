from __future__ import annotations

from datetime import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import TimeWindow, load_config
from tests.conftest import make_config

ROOT = Path(__file__).resolve().parents[1]


def test_example_config_loads():
    cfg = load_config(ROOT / "example-config.yaml")
    assert cfg.route.id == "dom-praca"
    assert cfg.schedule.snapshot_interval_s.normal is None
    assert cfg.schedule.intense_window.contains(time(7, 0))


def test_defaults(cfg):
    assert cfg.schedule.active_days == ["mon", "tue", "wed", "thu", "fri"]
    assert cfg.schedule.travel_time_interval_s.intense == 120
    assert cfg.tz.key == "Europe/Warsaw"


def test_unknown_key_rejected(tmp_path):
    with pytest.raises(ValidationError, match="extra"):
        make_config(tmp_path, schedul={"active_days": ["mon"]})


def test_segment_must_reference_known_camera(tmp_path):
    seg = {
        "id": "s", "name": "s", "camera_id": "nope",
        "origin": {"lat": 1, "lon": 1}, "destination": {"lat": 2, "lon": 2},
    }
    with pytest.raises(ValidationError, match="nieznaną kamerę"):
        make_config(tmp_path, segments=[seg])


def test_bad_time_rejected(tmp_path):
    with pytest.raises(ValidationError):
        make_config(tmp_path, schedule={"intense_window": {"from": "25:00", "to": "09:00"}})


def test_time_window_over_midnight():
    night = TimeWindow(**{"from": "22:00", "to": "05:00"})
    assert night.contains(time(23, 30))
    assert night.contains(time(4, 59))
    assert not night.contains(time(5, 0))
    assert not night.contains(time(12, 0))
