"""Config dosyalarını yükler. Bütün sayılar config/*.json'dadır."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def load_config(name: str) -> dict:
    """config/<name>.json dosyasını sözlük olarak döner."""
    return json.loads((CONFIG_DIR / f"{name}.json").read_text(encoding="utf-8"))


def resolve(path: str) -> Path:
    """Proje köküne göre göreli yolu çözer."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p
