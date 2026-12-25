"""7. aşama testleri: eventler, rekorlar, durum etiketleri ve izleme ekranı etkileşimi."""
import os

import pytest

from sim.agent import JAILED, OFF_DUTY, POLICE, THIEF
from sim.config import load_config
from sim.inventory import LEGENDARY
from sim.world import World


# --- eventler -------------------------------------------------------------
def test_bridge_event_closes_and_reopens():
    w = World(seed=2)
    w.run(5)
    assert w.events_mgr.trigger("bridge_closed")
    upper = next(b for b in w.graph.bridges if b.name == "Üst köprü")
    assert upper.closed
    assert not w.events_mgr.trigger("bridge_closed")           # zaten kapalı
    w.run(46)
    assert not upper.closed


def test_shift_change_takes_police_off_and_back():
    w = World(seed=2)
    w.run(5)
    assert w.events_mgr.trigger("shift_change")
    off = [a for a in w.agents if a.state == OFF_DUTY]
    assert len(off) == load_config("events")["shift_change"]["police_count"]
    assert all(not a.visible for a in off)
    w.run(41)
    assert all(a.state != OFF_DUTY for a in off)


def test_legendary_drop_is_taken_by_a_thief():
    w = World(seed=4)
    w.run(10)
    assert w.events_mgr.trigger("legendary_drop")
    assert len(w.events_mgr.ground_keys) == 1
    w.run(120)
    assert not w.events_mgr.ground_keys
    holders = [a for a in w.thieves() if any(k.kind == LEGENDARY for k in a.inv.keys)]
    took = [e for e in w.events if "yerdeki legendary key'i aldı" in e.text]
    assert took and (holders or w.event_counts["arrest"] or w.event_counts["alarm"])


def test_random_events_are_seeded_and_reproducible():
    cfg = load_config("events")
    cfg["random"]["enabled"] = True
    cfg["random"]["interval_sec"] = [20, 40]
    a = World(seed=9, events_cfg=cfg)
    b = World(seed=9, events_cfg=cfg)
    a.run(300)
    b.run(300)
    assert a.events_mgr.history and a.events_mgr.history == b.events_mgr.history
    assert all(src == "rastgele" for _, _, src in a.events_mgr.history)


def test_random_events_off_by_default_keeps_results():
    a, b = World(seed=1), World(seed=1)
    assert not a.events_mgr.random_enabled
    a.run(200)
    b.run(200)
    assert [e.text for e in a.events] == [e.text for e in b.events]
    assert not a.events_mgr.history


# --- rekorlar ve etiketler -----------------------------------------------
def test_records_and_labels():
    from render.labels import describe, records
    w = World(seed=3)
    w.run(400)
    rec = dict(records(w))
    assert rec["En büyük tek çıkış"] != "—"
    for a in w.agents:
        text, key = describe(w, a)
        assert text and key in ("danger", "loot", "safe", "dim", "normal", "hidden")
    t = w.thieves()[0]
    t.state, t.wait = JAILED, 12
    assert describe(w, t)[0].startswith("HAPİSTE")


# --- izleme ekranı --------------------------------------------------------
@pytest.fixture
def app():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    from main_watch import WatchApp
    pygame.init()
    r = load_config("render")
    screen = pygame.display.set_mode((r["window"]["width"], r["window"]["height"]))
    w = World(seed=5)
    w.run(120)
    a = WatchApp(r, w, screen)
    a.draw()
    yield a
    pygame.quit()


# --- kadro ekranı ----------------------------------------------------------
@pytest.fixture
def setup():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    from render.setup import SetupScreen
    pygame.init()
    screen = pygame.display.set_mode((1920, 1200))
    s = SetupScreen(load_config("render"), load_config("personalities"))
    s.draw(screen)

    def press(key):
        s.click(next(b for b in s.buttons if b.key == key).rect.center)
        s.draw(screen)
    s.press = press
    yield s
    pygame.quit()


def test_setup_picks_three_thieves_and_two_police(setup):
    assert setup.roster("thief") == load_config("personalities")["thief_roster"]
    for name, n in list(setup.roster("thief").items()):
        for _ in range(n + 1):                      # fazladan basmak eksiye düşürmez
            setup.press(f"-{name}")
    assert not setup.ready
    setup.press("start")
    assert setup.result is None                     # hırsızsız başlamaz
    for name in ("Agresif", "Evrimleşmiş", "Evrimleşmiş"):
        setup.press(f"+{name}")
    for _ in range(3):
        setup.press("-Evrim polisi")
    setup.press("start")
    assert setup.result == "start"
    assert setup.roster("thief") == {"Agresif": 1, "Evrimleşmiş": 2}
    assert setup.roster("police") == {"Evrim polisi": 2}


def test_setup_limits_and_default(setup):
    before = setup.roster("thief")
    setup.press("+Güvenli")                         # 8 / 8 dolu
    assert setup.roster("thief") == before
    setup.press("-Agresif")
    setup.press("+Güvenli")
    assert setup.total("thief") == 8 and setup.roster("thief") != before
    setup.press("default")
    assert setup.roster("thief") == before


def test_setup_leads_to_match_and_back(monkeypatch):
    """Kadro ekranı -> maç -> "Kadro" butonu -> aynı maça dönüş -> yeni maç -> çıkış."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import main_watch
    steps, worlds = [], []

    def fake_setup(fps, screen_of, setup, key):
        steps.append((setup.can_resume, setup.roster("thief")))
        setup.set_counts({"thief": {"Pusucu": 3}, "police": {"Kovalayan": 2}})
        return ["start", "resume", "start"][len(steps) - 1]

    def fake_match(app, fps, screenshot=None):
        app.draw()
        worlds.append(app.world)
        app.to_setup = False
        if len(worlds) < 3:
            app.click(_button(app, "setup").rect.center)
            assert not app.running
    monkeypatch.setattr(main_watch, "run_setup", fake_setup)
    monkeypatch.setattr(main_watch, "run_match", fake_match)
    assert main_watch.main([]) == 0
    assert [s[0] for s in steps] == [False, True, True] and steps[1][1] == {"Pusucu": 3}
    assert worlds[0] is worlds[1] and worlds[2] is not worlds[0]
    assert [a.name for a in worlds[0].agents] == ["Pusucu-1", "Pusucu-2", "Pusucu-3",
                                                  "Kovalayan-1", "Kovalayan-2"]


def test_real_loops_run(monkeypatch):
    """Gerçek döngüler: Enter ile başlar, birkaç kare sonra pencere kapatılır."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    import main_watch
    frames = []

    def post_enter(self, surf, original=main_watch.SetupScreen.draw):
        original(self, surf)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

    def few_frames(self, dt, original=main_watch.WatchApp.update):
        original(self, dt)
        frames.append(self.world.time)
        if len(frames) == 5:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
    monkeypatch.setattr(main_watch.SetupScreen, "draw", post_enter)
    monkeypatch.setattr(main_watch.WatchApp, "update", few_frames)
    assert main_watch.main([]) == 0
    assert 5 <= len(frames) < 10 and frames[-1] < 2


def _button(app, key):
    return next(b for b in app.toolbar.buttons if b.key == key)


def test_toolbar_buttons_work(app):
    app.click(_button(app, "pause").rect.center)
    assert app.paused
    app.draw()
    app.click(_button(app, "faster").rect.center)
    assert app.speeds[app.speed_i] == 2
    app.click(_button(app, "ev_shift").rect.center)
    assert any(a.state == OFF_DUTY for a in app.world.agents)
    app.click(_button(app, "ev_key").rect.center)
    assert app.world.events_mgr.ground_keys
    app.click(_button(app, "ev_bridge").rect.center)
    assert app.world.events_mgr.active("bridge_closed")
    app.draw()
    assert not _button(app, "ev_bridge").enabled                 # kapalıyken tekrar basılamaz


def test_clicking_cards_and_rows_selects(app):
    r, aid = app.strip.hits[3]
    app.click(r.center)
    assert app.selected_agent is app.world.agent(aid)
    app.draw()
    tab = next(r for r, team in app.strip.tab_hits if team == POLICE)
    app.click(tab.center)
    app.draw()
    r, aid = app.strip.hits[0]
    assert app.world.agent(aid).team == POLICE
    row, rid = app.sidebar.row_hits[0]
    app.click(row.center)
    assert app.selected_agent is app.world.agent(rid)


def test_screen_draws_after_resize(app):
    import pygame
    app.screen = pygame.display.set_mode((1280, 800))
    app.resize(1280, 800)
    app.draw()
    assert app.layout.map.w > 400 and app.layout.map.h > 300
