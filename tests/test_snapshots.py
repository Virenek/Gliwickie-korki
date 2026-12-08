from __future__ import annotations

import base64
import json

import httpx

from app.collector.snapshots import ItsClient, collect_snapshots
from app.cv.view_check import brightness, decode_jpeg, phash, ssim
from app.db import connect
from tests.conftest import jpeg, textured_jpeg


def map_objects(cams: list[dict]) -> dict:
    return {"items": [
        {"id": 201, "kind": 10, "details": {"id": 201, "lastSnapshotId": 1}},  # pojedyncza kamera (kind 10) bez `cams`
        {"id": "crs-900", "kind": 11, "details": {"id": "crs-900", "cams": cams}},
    ]}


class FakeIts:
    """Udaje API ITS: GetMapObjects + GetCamSnapshot."""

    def __init__(self, last_id: int, image: bytes, taken_at: int = 1_796_762_705):
        self.last_id = last_id
        self.image = image
        self.taken_at = taken_at
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/api/Map/GetMapObjects":
            assert json.loads(request.content) == {"kinds": [11]}
            return httpx.Response(200, json=map_objects([
                {"id": 502, "lastValidSnapshotId": 999, "outdatedData": False},
                {"id": 501, "lastValidSnapshotId": self.last_id, "outdatedData": False},
            ]))
        if request.url.path == "/api/Cam/GetCamSnapshot":
            sid = int(request.url.params["snapshotId"])
            return httpx.Response(200, json={
                "id": sid, "camId": 501, "takenAt": self.taken_at + sid, "hasData": True,
                "imageBase64": base64.b64encode(self.image).decode(),
            })
        return httpx.Response(404)

    def client(self) -> ItsClient:
        return ItsClient("test-agent", transport=httpx.MockTransport(self.handler))


async def test_downloads_only_new_snapshots(cfg):
    conn = connect(":memory:")
    its = FakeIts(last_id=100, image=jpeg(90))
    client = its.client()

    rows = await collect_snapshots(cfg, conn, client, now_ts=0)
    assert len(rows) == 1 and rows[0].ok and rows[0].its_snapshot_id == 100
    assert rows[0].view_ok is None  # brak obrazu referencyjnego
    assert abs(rows[0].brightness - 90) < 3
    assert (cfg.retention.snapshots_dir / "cam-a").glob("*.jpg")

    rows = await collect_snapshots(cfg, conn, client, now_ts=60)
    assert rows == []  # ten sam lastValidSnapshotId → bez pobierania obrazu
    snapshot_calls = [r for r in its.requests if r.url.path.endswith("GetCamSnapshot")]
    assert len(snapshot_calls) == 1
    assert its.requests[0].headers["user-agent"] == "test-agent"

    its.last_id = 101
    rows = await collect_snapshots(cfg, conn, client, now_ts=300)
    assert [r.its_snapshot_id for r in rows] == [101]
    assert conn.execute("SELECT COUNT(*) FROM snapshot WHERE ok = 1").fetchone()[0] == 2
    await client.aclose()


async def test_missing_camera_recorded_as_error(cfg, tmp_path):
    from tests.conftest import make_config

    cfg = make_config(tmp_path, cameras=[{"id": "cam-a", "name": "A", "its_cam_id": 5}], segments=[])
    conn = connect(":memory:")
    client = FakeIts(last_id=100, image=jpeg()).client()
    rows = await collect_snapshots(cfg, conn, client, now_ts=42)
    assert len(rows) == 1 and not rows[0].ok and "nie występuje" in rows[0].error
    await client.aclose()


async def test_api_failure_recorded_and_not_raised(cfg):
    conn = connect(":memory:")
    client = ItsClient("t", transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    rows = await collect_snapshots(cfg, conn, client, now_ts=42)
    assert len(rows) == 1 and not rows[0].ok and "GetMapObjects" in rows[0].error
    await client.aclose()


async def test_view_check_against_reference(cfg):
    ref_dir = cfg.view_check.reference_dir
    ref_dir.mkdir(parents=True)
    (ref_dir / "cam-a.jpg").write_bytes(textured_jpeg())
    conn = connect(":memory:")

    same = FakeIts(last_id=1, image=textured_jpeg(gain=0.6)).client()  # ten sam kadr, ciemniej
    assert (await collect_snapshots(cfg, conn, same, 0))[0].view_ok is True
    other = FakeIts(last_id=2, image=textured_jpeg(shift_px=96)).client()  # kamera obrócona
    assert (await collect_snapshots(cfg, conn, other, 0))[0].view_ok is False
    await same.aclose()
    await other.aclose()


def test_image_stats():
    a = decode_jpeg(jpeg(50, pattern=True))
    b = decode_jpeg(jpeg(50, pattern=True))
    assert phash(a) == phash(b) and len(phash(a)) == 16
    assert ssim(a, b) > 0.99
    assert brightness(decode_jpeg(jpeg(10))) < brightness(decode_jpeg(jpeg(200)))
