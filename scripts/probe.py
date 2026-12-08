"""M0: jednorazowy odczyt czasu przejazdu z Waze (trasa + odcinki) i opcjonalnie jednej stopklatki ITS.

Użycie:
    uv run scripts/probe.py [--config config.yaml] [--alternatives 3] [--snapshots]
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml
from pywaze import route_calculator

USER_AGENT = "korki-gliwice/0.1 (projekt prywatny, niska czestotliwosc)"
ITS_SNAPSHOT_URL = "https://its.gliwice.eu/api/Cam/GetCamSnapshot"
ITS_MAP_OBJECTS_URL = "https://its.gliwice.eu/api/Map/GetMapObjects"
ITS_KIND_CROSSING = 11
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}


def coords(point: dict) -> str:
    return f"{point['lat']},{point['lon']}"


async def probe_waze(cfg: dict, alternatives: int) -> None:
    route = cfg["route"]
    async with route_calculator.WazeRouteCalculator(region="EU", timeout=30) as client:
        results = await client.calc_routes(
            coords(route["origin"]), coords(route["destination"]), alternatives=alternatives
        )
        print(f"Trasa: {route['name']}")
        for i, r in enumerate(results, 1):
            print(f"\n[{i}] {r.name or '(bez nazwy)'}: {r.duration:.1f} min, {r.distance:.2f} km")
            streets = [s for s in dict.fromkeys(r.street_names) if s]
            print("    ulice: " + " → ".join(streets))

        for seg in cfg.get("segments", []):
            res = await client.calc_routes(coords(seg["origin"]), coords(seg["destination"]))
            r = res[0]
            print(f"\nOdcinek {seg['name']}: {r.duration:.1f} min, {r.distance:.2f} km"
                  f" ({' → '.join(s for s in dict.fromkeys(r.street_names) if s)})")


def resolve_latest_snapshots(client: httpx.Client) -> dict[int, dict]:
    """camId -> metadane kamery (z lastValidSnapshotId) ze wszystkich skrzyżowań ITS."""
    resp = client.post(ITS_MAP_OBJECTS_URL, json={"kinds": [ITS_KIND_CROSSING]})
    resp.raise_for_status()
    cams: dict[int, dict] = {}
    for item in resp.json()["items"]:
        for cam in item.get("details", {}).get("cams", []):
            cams[cam["id"]] = cam
    return cams


def probe_snapshots(cfg: dict, out_dir: Path) -> None:
    with httpx.Client(headers=HEADERS, timeout=15) as client:
        latest = resolve_latest_snapshots(client)
        for cam_cfg in cfg.get("cameras", []):
            meta = latest.get(cam_cfg["its_cam_id"])
            if meta is None:
                print(f"\nKamera {cam_cfg['id']}: brak w GetMapObjects")
                continue
            if meta["outdatedData"]:
                print(f"\nKamera {cam_cfg['id']}: outdatedData=true")
            probe_snapshot(client, meta["lastValidSnapshotId"], out_dir)


def probe_snapshot(client: httpx.Client, snapshot_id: int, out_dir: Path) -> None:
    resp = client.get(ITS_SNAPSHOT_URL, params={"snapshotId": snapshot_id})
    resp.raise_for_status()
    data = resp.json()
    cam = data["cam"]
    taken = datetime.fromtimestamp(data["takenAt"], tz=timezone.utc)
    img = base64.b64decode(data["imageBase64"])
    path = out_dir / str(cam["id"]) / f"{data['takenAt']}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(img)
    print(f"\nSnapshot {data['id']}: kamera {cam['id']} „{cam['placeName']}”, "
          f"zrobiony {taken:%Y-%m-%d %H:%M:%S} UTC, {len(img)} B → {path}")
    print(f"    lastSnapshotId={cam['lastSnapshotId']}, outdatedData={cam['outdatedData']}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--alternatives", type=int, default=3)
    ap.add_argument("--snapshots", action="store_true", help="pobierz najnowszą klatkę każdej kamery z configu")
    ap.add_argument("--out", default="data/snapshots")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    asyncio.run(probe_waze(cfg, args.alternatives))
    if args.snapshots:
        probe_snapshots(cfg, Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
