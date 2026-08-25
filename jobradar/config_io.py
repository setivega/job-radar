"""Load/save helpers. Settings live in config.yaml (hand-edited, commented);
profiles live in profiles.yaml (editable via the web UI, rewritten on save)."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"
PROFILES_PATH = ROOT / "profiles.yaml"


def load_profiles(path=PROFILES_PATH) -> dict:
    data = yaml.safe_load(open(path)) or {}
    return data.get("profiles", data)


def load_all(config_path=CONFIG_PATH, profiles_path=PROFILES_PATH) -> dict:
    cfg = yaml.safe_load(open(config_path)) or {}
    cfg["profiles"] = load_profiles(profiles_path)
    return cfg


def save_profiles(profiles: dict, path=PROFILES_PATH) -> None:
    with open(path, "w") as f:
        yaml.safe_dump({"profiles": profiles}, f, sort_keys=False,
                       allow_unicode=True, width=100)
