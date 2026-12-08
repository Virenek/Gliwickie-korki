from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.config import Config


def make_config(tmp_path: Path, **overrides) -> Config:
    raw = {
        "route": {
            "id": "dom-praca",
            "name": "Dom → Praca",
            "origin": {"lat": 50.0, "lon": 18.0},
            "destination": {"lat": 50.1, "lon": 18.1},
        },
        "segments": [
            {
                "id": "seg-1",
                "name": "Odcinek 1",
                "origin": {"lat": 50.01, "lon": 18.01},
                "destination": {"lat": 50.02, "lon": 18.02},
                "camera_id": "cam-a",
            }
        ],
        "cameras": [{"id": "cam-a", "name": "Kamera A", "its_cam_id": 501}],
        "retention": {"snapshots_dir": str(tmp_path / "snapshots")},
        "view_check": {"reference_dir": str(tmp_path / "reference")},
        "storage": {"db_path": str(tmp_path / "korki.db")},
    }
    raw.update(overrides)
    return Config.model_validate(raw)


def jpeg(value: int = 128, size: tuple[int, int] = (64, 36), pattern: bool = False) -> bytes:
    w, h = size
    img = np.full((h, w, 3), value, dtype=np.uint8)
    if pattern:
        img[: h // 2, : w // 2] = 255 - value
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    return make_config(tmp_path)


def textured_jpeg(shift_px: int = 0, gain: float = 1.0, size: tuple[int, int] = (640, 360)) -> bytes:
    """Deterministyczna „scena” z teksturą; shift_px przesuwa kadr, gain zmienia jasność."""
    w, h = size
    rng = np.random.default_rng(7)
    base = cv2.resize(rng.integers(0, 255, (h // 20, w // 20), dtype=np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    img = np.roll(base, shift_px, axis=1)
    img = np.clip(img.astype(np.float32) * gain, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    assert ok
    return buf.tobytes()
