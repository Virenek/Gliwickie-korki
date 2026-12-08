"""Tryb dodatku Home Assistant OS.

- `/config/config.yaml` — trasa, odcinki, kamery (mapowanie `addon_config`, edytowalne np. w Studio Code Server).
- `/data/options.json` — opcje dodatku z formularza HA.
- `/data` — trwałe dane (SQLite, obrazy referencyjne); `/tmp` — tmpfs w RAM na surowe klatki (nie zużywa karty SD).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from app.config import Config, load_config

ADDON_CONFIG = Path("/config/config.yaml")
ADDON_OPTIONS = Path("/data/options.json")
ADDON_DATA = Path("/data")
ADDON_TMP = Path("/tmp")
EXAMPLE_CONFIG = Path(__file__).resolve().parents[1] / "example-config.yaml"


class AddonSetupError(RuntimeError):
    """Konfiguracja wymaga działania użytkownika; komunikat jest dla niego."""


def load_addon_config(
    config_path: Path = ADDON_CONFIG,
    options_path: Path = ADDON_OPTIONS,
    data_dir: Path = ADDON_DATA,
    tmp_dir: Path = ADDON_TMP,
    example: Path = EXAMPLE_CONFIG,
) -> Config:
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(example, config_path)
        raise AddonSetupError(
            f"Utworzono wzór {config_path}. Uzupełnij trasę, odcinki i kamery "
            "(np. w Studio Code Server: /addon_configs/…korki_gliwice/config.yaml) i uruchom dodatek ponownie."
        )
    cfg = load_config(config_path)
    if cfg.route.origin.lat == 0 and cfg.route.origin.lon == 0:
        raise AddonSetupError(f"{config_path} ma jeszcze wartości przykładowe (0, 0). Uzupełnij trasę i uruchom ponownie.")

    options = json.loads(options_path.read_text(encoding="utf-8")) if options_path.exists() else {}
    user_agent = cfg.user_agent
    contact = (options.get("contact") or "").strip()
    if contact:
        user_agent = f"korki-gliwice/0.2 (projekt prywatny; kontakt: {contact})"

    return cfg.model_copy(
        update={
            "user_agent": user_agent,
            "storage": cfg.storage.model_copy(update={"db_path": data_dir / "korki.db"}),
            "retention": cfg.retention.model_copy(update={"snapshots_dir": tmp_dir / "snapshots"}),
            "view_check": cfg.view_check.model_copy(update={"reference_dir": data_dir / "reference"}),
        }
    )
