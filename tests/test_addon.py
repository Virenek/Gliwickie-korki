from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from app.addon import EXAMPLE_CONFIG, AddonSetupError, load_addon_config

ROOT = Path(__file__).resolve().parents[1]


def _write_cfg(path: Path, lat: float = 50.0) -> None:
    raw = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    raw["route"]["origin"] = {"lat": lat, "lon": 18.0}
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


def test_first_start_creates_template_and_stops(tmp_path):
    cfg_path = tmp_path / "config" / "config.yaml"
    with pytest.raises(AddonSetupError, match="Utworzono wzór"):
        load_addon_config(cfg_path, tmp_path / "options.json", tmp_path / "data", tmp_path / "tmp")
    assert cfg_path.read_text(encoding="utf-8") == EXAMPLE_CONFIG.read_text(encoding="utf-8")


def test_placeholder_route_rejected(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    shutil.copyfile(EXAMPLE_CONFIG, cfg_path)
    with pytest.raises(AddonSetupError, match="przykładowe"):
        load_addon_config(cfg_path, tmp_path / "options.json", tmp_path / "data", tmp_path / "tmp")


def test_paths_and_contact_overridden(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    _write_cfg(cfg_path)
    (tmp_path / "options.json").write_text(json.dumps({"contact": "ja@example.com"}), encoding="utf-8")
    cfg = load_addon_config(cfg_path, tmp_path / "options.json", tmp_path / "data", tmp_path / "tmp")
    assert cfg.storage.db_path == tmp_path / "data" / "korki.db"
    assert cfg.retention.snapshots_dir == tmp_path / "tmp" / "snapshots"
    assert cfg.view_check.reference_dir == tmp_path / "data" / "reference"
    assert "kontakt: ja@example.com" in cfg.user_agent


def test_addon_files_consistent():
    addon = yaml.safe_load((ROOT / "korki_gliwice" / "config.yaml").read_text(encoding="utf-8"))
    assert addon["slug"] == "korki_gliwice" and "aarch64" in addon["arch"]
    assert set(addon["options"]) == set(addon["schema"])
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{addon["version"]}"' in project, "wersja dodatku i pyproject.toml muszą być równe"
    assert (ROOT / "repository.yaml").exists()


def test_only_addon_folder_has_config_files():
    """Supervisor wczytuje każdy `**/config.{yaml,yml,json}` jako dodatek (poza ukrytymi katalogami i rootfs)."""
    import subprocess

    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    found = [
        p for p in tracked
        if Path(p).name.startswith("config.") and Path(p).suffix in {".yaml", ".yml", ".json"}
        and not any(part.startswith(".") or part == "rootfs" for part in Path(p).parts)
    ]
    assert found == ["korki_gliwice/config.yaml"]
