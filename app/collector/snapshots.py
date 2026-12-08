"""Stopklatki z kamer ITS Gliwice.

Źródło (ustalone w M0):
- `POST /api/Map/GetMapObjects` z `{"kinds": [11]}` → `items[].details.cams[]` z `lastValidSnapshotId`,
- `GET /api/Cam/GetCamSnapshot?snapshotId=<id>` → JSON z `takenAt` i `imageBase64` (JPEG).

Kamera odświeża się co ~5 min, więc klatkę pobieramy tylko po zmianie `lastValidSnapshotId`.
"""

from __future__ import annotations

import base64
import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import Camera, Config
from app.cv.view_check import brightness, check_view, decode_jpeg, phash
from app.db import Snapshot, insert_snapshot, last_its_snapshot_id

log = logging.getLogger(__name__)

ITS_BASE_URL = "https://its.gliwice.eu"
MAP_OBJECTS_PATH = "/api/Map/GetMapObjects"
SNAPSHOT_PATH = "/api/Cam/GetCamSnapshot"
KIND_CROSSING = 11


@dataclass(frozen=True)
class CamState:
    its_cam_id: int
    last_valid_snapshot_id: int
    outdated: bool


@dataclass(frozen=True)
class CamSnapshot:
    snapshot_id: int
    taken_at: int
    jpeg: bytes


class ItsClient:
    def __init__(self, user_agent: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(
            base_url=ITS_BASE_URL,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=15,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def cam_states(self) -> dict[int, CamState]:
        resp = await self._http.post(MAP_OBJECTS_PATH, json={"kinds": [KIND_CROSSING]})
        resp.raise_for_status()
        states: dict[int, CamState] = {}
        for item in resp.json().get("items", []):
            for cam in (item.get("details") or {}).get("cams", []):
                states[cam["id"]] = CamState(cam["id"], cam["lastValidSnapshotId"], bool(cam.get("outdatedData")))
        return states

    async def snapshot(self, snapshot_id: int) -> CamSnapshot:
        resp = await self._http.get(SNAPSHOT_PATH, params={"snapshotId": snapshot_id})
        resp.raise_for_status()
        data = resp.json()
        if not data.get("hasData") or not data.get("imageBase64"):
            raise ValueError(f"klatka {snapshot_id} bez danych")
        return CamSnapshot(data["id"], int(data["takenAt"]), base64.b64decode(data["imageBase64"]))


async def collect_snapshots(cfg: Config, conn: sqlite3.Connection, client: ItsClient, now_ts: int) -> list[Snapshot]:
    """Pobiera nowe klatki skonfigurowanych kamer. Błędy zapisuje jako ok=false, nie rzuca."""
    if not cfg.cameras:
        return []
    rows: list[Snapshot] = []
    try:
        states = await client.cam_states()
    except Exception as exc:  # noqa: BLE001
        for cam in cfg.cameras:
            rows.append(_error_row(conn, cam, now_ts, f"GetMapObjects: {exc!r}"))
        return rows

    for cam in cfg.cameras:
        state = states.get(cam.its_cam_id)
        if state is None:
            rows.append(_error_row(conn, cam, now_ts, f"kamera {cam.its_cam_id} nie występuje w GetMapObjects"))
            continue
        if state.last_valid_snapshot_id == last_its_snapshot_id(conn, cam.id):
            continue  # brak nowej klatki
        try:
            snap = await client.snapshot(state.last_valid_snapshot_id)
            rows.append(_store(cfg, conn, cam, snap))
        except Exception as exc:  # noqa: BLE001
            rows.append(_error_row(conn, cam, now_ts, repr(exc)[:500]))
    return rows


def _store(cfg: Config, conn: sqlite3.Connection, cam: Camera, snap: CamSnapshot) -> Snapshot:
    img = decode_jpeg(snap.jpeg)
    path = cfg.retention.snapshots_dir / cam.id / f"{snap.taken_at}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(snap.jpeg)
    row = Snapshot(
        ts=snap.taken_at,
        camera_id=cam.id,
        its_snapshot_id=snap.snapshot_id,
        path=str(path),
        brightness=round(brightness(img), 1),
        phash=phash(img),
        view_ok=check_view(img, cfg.view_check.reference_dir, cam.id, cfg.view_check.min_ssim),
        ok=True,
    )
    insert_snapshot(conn, row)
    log.info(
        "snapshot",
        extra={"camera_id": cam.id, "its_snapshot_id": snap.snapshot_id, "brightness": row.brightness, "view_ok": row.view_ok},
    )
    return row


def _error_row(conn: sqlite3.Connection, cam: Camera, now_ts: int, error: str) -> Snapshot:
    row = Snapshot(now_ts, cam.id, None, None, None, None, None, False, error)
    insert_snapshot(conn, row)
    log.warning("snapshot failed", extra={"camera_id": cam.id, "error": error})
    return row


def enforce_retention(snapshots_dir: Path, max_per_camera: int, max_age_days: int, now: float | None = None) -> int:
    """Usuwa klatki starsze niż `max_age_days` i nadmiarowe ponad `max_per_camera` (najstarsze). Zwraca liczbę usuniętych."""
    if not snapshots_dir.exists():
        return 0
    now = time.time() if now is None else now
    cutoff = now - max_age_days * 86400
    removed = 0
    for cam_dir in (d for d in snapshots_dir.iterdir() if d.is_dir()):
        files = sorted(cam_dir.glob("*.jpg"), key=lambda f: f.stat().st_mtime, reverse=True)
        for i, f in enumerate(files):
            if i >= max_per_camera or f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
    return removed
