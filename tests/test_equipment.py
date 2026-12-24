"""Ekipman (silah, zırh, araba), test için rastgele atama ve bilgi kartı."""
import os

import pytest

from sim.agent import POLICE, THIEF
from sim.config import load_config
from sim.world import World


def world_with_random_gear(seed=42):
    cfg = load_config("sim")
    cfg["test_equipment"]["random"] = True
    return World(cfg=cfg, seed=seed)


def test_random_gear_is_deterministic_and_in_range():
    a, b = world_with_random_gear(), world_with_random_gear()
    gear = lambda w: [(x.level, x.weapon_level, x.armor_level, x.car_level) for x in w.agents]
    assert gear(a) == gear(b)
    te = load_config("sim")["test_equipment"]
    for x in a.agents:
        assert te["level"][0] <= x.level <= te["level"][1]
        if x.team == THIEF:
            assert 1 <= x.weapon_level <= 3 and 0 <= x.armor_level <= 3 and 1 <= x.car_level <= 3
        else:
            assert x.weapon_level == x.armor_level == x.car_level == x.level   # polis: level kadar
    assert len({g for g in gear(a)}) > 3                                     # gerçekten çeşitli


def test_random_gear_does_not_change_roster_or_spawns():
    cfg = load_config("sim")
    cfg["test_equipment"]["random"] = False
    plain = World(cfg=cfg, seed=42)
    rnd = world_with_random_gear(42)
    assert [(x.name, x.node) for x in plain.agents] == [(x.name, x.node) for x in rnd.agents]


def test_car_sets_speed():
    w = World(seed=1)
    t = w.thieves()[0]
    base = w.cfg["movement"]["base_speed"]
    for lvl, mult in ((1, 1.00), (2, 1.15), (3, 1.30)):
        t.car_level = lvl
        w.apply_car(t)
        assert t.speed == pytest.approx(base * mult)


def test_car_stays_and_gear_resets_on_death():
    w = World(seed=1)
    a, b = w.thieves()[0], w.thieves()[1]
    b.weapon_level, b.armor_level, b.car_level = 3, 2, 3
    from sim.combat import kill
    kill(w, b, a)
    assert (b.weapon_level, b.armor_level, b.car_level) == (1, 0, 3)
    assert (a.weapon_level, a.armor_level) == (3, 2)


def test_character_panel_draws_for_everyone_and_updates_live():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    from pathlib import Path

    import pygame
    from render.agents_view import AgentsView
    from render.hud import Theme
    from render.panel import CharacterPanel
    from sim.config import resolve
    pygame.init()
    screen = pygame.display.set_mode((1920, 1200))
    r = load_config("render")
    w = world_with_random_gear()
    w.run(20)
    panel = CharacterPanel(Theme(r), AgentsView(r), Path(resolve(r["card"]["items_dir"])), r)
    for x in w.agents:
        h = panel.draw(screen, 1450, 60, 450, w, x)
        assert 200 < h < 700 and len(panel.slot_hits) == 3
    # canlı güncelleme: sabit senaryo (level 1 silahlı Agresif para kazanıp silah alır)
    w2 = World(seed=2)
    t = next(a for a in w2.thieves() if a.personality.type_name == "Agresif")
    panel.draw(screen, 1450, 60, 450, w2, t)
    assert panel.slot_hits[0][1][0] == "Silah Lv1"
    t.level, t.inv.banked = 2, 30000
    w2.economy.shop(w2, t)
    panel.draw(screen, 1450, 60, 450, w2, t)
    assert panel.slot_hits[0][1][0] == "Silah Lv2"
    assert w2.agent_notes(t)[-1][1].startswith("Silah 2 aldı")
    pygame.quit()
