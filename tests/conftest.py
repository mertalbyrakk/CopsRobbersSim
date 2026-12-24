"""Testlerde rastgele test ekipmanı kapalı: kurallar bilinen level 1 değerleriyle doğrulanır."""
import pytest

import sim.world as world_mod
from sim.config import load_config as _real_load


@pytest.fixture(autouse=True)
def no_random_equipment(monkeypatch):
    def load(name):
        cfg = _real_load(name)
        if name == "sim":
            cfg.setdefault("test_equipment", {})["random"] = False
        return cfg
    monkeypatch.setattr(world_mod, "load_config", load)
