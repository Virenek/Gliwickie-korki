"""Uruchomienie samego kolektora: `uv run python -m app.collector [--config config.yaml | --addon]`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from app.collector.scheduler import Collector
from app.collector.snapshots import ItsClient
from app.addon import AddonSetupError, load_addon_config
from app.config import Config, load_config
from app.db import connect
from app.logging_setup import setup_logging

log = logging.getLogger("app.collector")


async def run(cfg: Config) -> None:
    conn = connect(cfg.storage.db_path)
    its = ItsClient(cfg.user_agent)
    collector = Collector(cfg, conn, its)
    sched = collector.start()
    log.info("collector started", extra={"route": cfg.route.id, "segments": len(cfg.segments), "cameras": len(cfg.cameras)})
    try:
        await asyncio.Event().wait()
    finally:
        sched.shutdown(wait=False)
        await its.aclose()
        conn.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--addon", action="store_true", help="tryb dodatku HA: /config/config.yaml, /data, /tmp")
    args = ap.parse_args()
    setup_logging()
    try:
        cfg = load_addon_config() if args.addon else load_config(args.config)
    except AddonSetupError as exc:
        log.error(str(exc))
        sys.exit(1)
    try:
        asyncio.run(run(cfg))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
