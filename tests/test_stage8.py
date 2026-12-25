"""8. aşama testleri: denge testi koşusu, istatistikler, sabit event takvimi, rapor."""
import copy
import math
import re

import pytest

from sim import robbery
from sim.agent import DOWN, IDLE, POLICE
from sim.ai_police import PoliceAI
from sim.ai_thief import SEEN_POLICE, ThiefAI
from sim.balance import (BANK, Roster, apply_changes, build_sweep, load_world_configs, play,
                         run_matches, snapshot)
from sim.balance_stats import Results, mean_ci, t95, wilson
from sim.config import load_config
from sim.inventory import LEGENDARY, Key
from sim.world import World

PERS = load_config("personalities")
DEFAULT = Roster.make(PERS["thief_roster"], PERS["police_roster"], PERS)


# --- sayaçlar -------------------------------------------------------------
def _at_bank(w):
    a = w.thieves()[0]
    a.place_at(w.graph, w.graph.venue_by_name[BANK].node)
    a.inv.keys.append(Key(LEGENDARY))
    assert robbery.start_robbery(w, a)
    return a


def test_legendary_try_and_win_are_counted_per_venue():
    w = World(seed=1)
    a = _at_bank(w)
    assert a.inv.legendary_tries == {BANK: 1} and a.inv.legendary_wins == {}
    robbery.finish_activity(w, a)
    assert a.inv.legendary_wins == {BANK: 1}
    s = snapshot(a)
    assert (s["bank_tries"], s["bank_wins"], s["gallery_tries"]) == (1, 1, 0)


def test_aborted_legendary_is_a_try_but_not_a_win():
    w = World(seed=1)
    a = _at_bank(w)
    robbery.abort_activity(w, a)
    assert a.inv.legendary_tries == {BANK: 1} and a.inv.legendary_wins == {}


# --- event takvimi --------------------------------------------------------
def test_event_calendar_does_not_depend_on_match_state():
    cfg = copy.deepcopy(load_config("events"))
    cfg["random"].update(enabled=True, interval_sec=[5, 10],
                         weights={"shift_change": 1.0, "legendary_drop": 1.0})
    cfg["shift_change"]["duration_sec"] = 1

    def calendar(police_down, manual):
        w = World(seed=3, events_cfg=cfg)
        cops = [a for a in w.agents if a.team == POLICE]
        drops = []
        for i in range(2000):
            for n, c in enumerate(cops):           # görevdeki polis sayısı farklı
                c.state = DOWN if n < police_down else IDLE
            if manual and i == 100:
                w.events_mgr.trigger("legendary_drop")
            w.events_mgr.tick(0.05)
            w.time += 0.05
            drops += [(k.node, k.dropped_at) for k in w.events_mgr.ground_keys]
            w.events_mgr.ground_keys.clear()
        return [h for h in w.events_mgr.history if h[2] == "rastgele"], drops

    base_hist, base_drops = calendar(0, False)
    assert {k for _, k, _ in base_hist} == {"shift_change", "legendary_drop"}
    assert calendar(3, False) == (base_hist, base_drops)
    hist, drops = calendar(0, True)
    assert hist == base_hist and set(base_drops) <= set(drops)


# --- kadrolar -------------------------------------------------------------
def test_sweeps_have_fixed_team_sizes_and_include_default():
    bal = load_config("balance")
    for name in bal["sweeps"]:
        sw = build_sweep(name, bal, PERS)
        assert DEFAULT in [r for _, r in sw.points]
        for _, r in sw.points:
            assert sum(n for _, n in r.thieves) == 8
            assert sum(n for _, n in r.police) == 5


def test_roster_is_canonical_and_rejects_unknown_types():
    a = Roster.make({"Pusucu": 2, "Güvenli": 6}, {"Devriye": 5}, PERS)
    assert a == Roster.make({"Güvenli": 6, "Pusucu": 2, "Agresif": 0}, {"Devriye": 5}, PERS)
    with pytest.raises(ValueError):
        Roster.make({"Yok": 8}, {"Devriye": 5}, PERS)


# --- koşu -----------------------------------------------------------------
def test_parallel_equals_serial_and_checkpoints_equal_shorter_match():
    cfgs = load_world_configs(True)
    other = Roster.make({"Güvenli": 1, "Agresif": 6, "Pusucu": 1}, PERS["police_roster"], PERS)
    rosters = [DEFAULT, other, DEFAULT]                     # tekrar eden bir kez oynanır
    serial = run_matches(rosters, [1, 2], [60, 180], cfgs, workers=1)
    assert len(serial) == 2 * 2 * 2 * 13
    assert run_matches(rosters, [1, 2], [60, 180], cfgs, workers=3) == serial
    short = play(DEFAULT, 1, [60], cfgs)
    assert short == [r for r in serial if (r["roster"], r["seed"], r["t"]) == (DEFAULT.key, 1, 60)]


def test_play_matches_plain_world_run():
    cfgs = load_world_configs(False)
    w = World(seed=7)
    w.run(200)
    rows = play(DEFAULT, 7, [200], cfgs)
    assert [{k: r[k] for k in snapshot(a)} for r, a in zip(rows, w.agents)] \
        == [snapshot(a) for a in w.agents]


# --- banka/galeri ayarları ------------------------------------------------
def _responders(cap, plans=()):
    """Alarm sürerken sırayla düşünen polislerden kaçı banka ya da soyan hırsızla ilgilenir."""
    cfg = load_config("ai_police")
    cfg["alarm"]["max_responders"] = cap
    w, ai = World(seed=1), PoliceAI(cfg)
    robber = _at_bank(w)
    cops = [a for a in w.agents if a.team == POLICE]
    for c, plan in zip(cops, plans):
        c.memory["plan"] = plan
    for c in cops:
        c.place_at(w.graph, robber.node)          # hepsi hırsızı görüyor
        ai._sense(w, c)
    for _ in range(3):
        for c in cops:
            c.memory["plan"] = ai.options(w, c)[0].key
    return sum(c.memory["plan"] in (("alarm", BANK), ("chase", robber.id)) for c in cops)


def test_alarm_cap_limits_runners_and_chasers_together():
    assert _responders(None) == 5
    assert [_responders(n) for n in (1, 2, 3)] == [1, 2, 3]
    # sınırdan fazlası zaten yoldaysa fazlalık bırakır, hepsi birden vazgeçmez
    assert _responders(2, [("chase", 0)] * 5) == 2


def test_wounded_responder_is_not_replaced():
    cfg = load_config("ai_police")
    cfg["alarm"]["max_responders"] = 1
    w, ai = World(seed=1), PoliceAI(cfg)
    robber = _at_bank(w)
    first, second = [a for a in w.agents if a.team == POLICE][:2]
    second.memory["plan"] = ("alarm", BANK)
    assert ai._full_alarms(w, first) == {BANK}
    second.memory["plan"] = ("heal", None)                     # yaralandı, karakola dönüyor
    assert ai._full_alarms(w, first) == {BANK} and ai._full_alarms(w, second) == set()
    robbery.abort_activity(w, robber)
    robber.inv.keys.append(Key(LEGENDARY))
    w.venue_states[BANK].last_by.clear()
    w.venue_states[BANK].last_robbed_at = -1e9
    assert robbery.start_robbery(w, robber)                    # yeni soygun: yeni ekip
    assert ai._full_alarms(w, first) == set()


def test_legendary_threshold_only_affects_legendary_robbery():
    def flees(threshold, legendary):
        cfg = load_config("ai_thief")
        cfg["abort"]["legendary_threshold"] = threshold
        w, ai = World(seed=1), ThiefAI(cfg)
        a = _at_bank(w)                           # Güvenli
        a.activity.data["legendary"] = legendary
        x = a.x + 75                              # menzil dışında, yaklaşan polis: tehlike 0,5
        a.memory["seen"] = {99: (SEEN_POLICE, x, a.y, w.time)}
        a.memory["prev_dist"] = {99: 90.0}
        return ai._should_flee(w, a)
    assert flees(None, True) and flees(0.7, False) and not flees(0.7, True)


def _wants_legendary(police_at=None, level=1, **legendary):
    cfg = load_config("ai_thief")
    cfg["legendary"].update({"clear_dist": None, "min_strength": None, **legendary})
    w, ai = World(seed=1), ThiefAI(cfg)
    a = w.thieves()[0]
    a.level = a.weapon_level = level
    a.inv.keys.append(Key(LEGENDARY))
    if police_at is not None:
        a.memory["seen"] = {99: (SEEN_POLICE, a.x + police_at, a.y, w.time)}
    return any(o.kind == "legendary" for o in ai.options(w, a))


def test_thief_waits_until_no_police_is_near():
    assert _wants_legendary(police_at=100)                     # kural kapalı: eskisi gibi
    assert not _wants_legendary(police_at=100, clear_dist=150)
    assert _wants_legendary(clear_dist=150)


def test_thief_waits_until_strong_enough():
    assert _wants_legendary(level=1)
    assert not _wants_legendary(level=1, min_strength=1.0)     # 10 / 14
    assert _wants_legendary(level=2, min_strength=1.0)         # 22 / 14


def _thief_with(**habits):
    pers = copy.deepcopy(PERS)
    pers["thief_types"]["Güvenli"].update(habits)
    return World(seed=1, personalities_cfg=pers).thieves()[0]


def test_own_habits_override_shared_config():
    from sim.personality import own
    assert own(_thief_with(), "min_win", 0.35) == 0.35
    assert own(_thief_with(min_win=0.0), "min_win", 0.35) == 0.0


def test_strong_thief_fears_less():
    cfg = load_config("ai_thief")
    cfg["value"]["power_trust"] = 3.0
    w, ai = World(seed=1), ThiefAI(cfg)
    a = w.thieves()[0]

    def look():
        ai.options(w, a)
        return a.memory["exposure"], ai._worth(a, 40000), ai.base_hazard(a)
    a.weapon_level = 1
    weak = look()
    assert weak[0] == 1.0                                       # level 1: polisten zayıf
    a.level = a.weapon_level = 3
    strong = look()
    assert strong[0] < 0.1 and strong[1] > weak[1] and strong[2] < weak[2]
    a.hp = 20
    assert look()[0] == 1.0                                     # yaralıyken yine korkar
    cfg["value"]["power_trust"] = 0.0
    a.hp = 100
    assert look()[0] == 1.0


def test_attack_never_starts_beyond_disengage_distance():
    cfgs = load_world_configs(True)
    lim = cfgs["combat"]["thief_hostility"]["disengage_dist"]
    w = World(seed=2)
    ai, starts = w.controllers["thief"], []
    original = ai._start_attack

    def spy(world, a, o):
        t = world.agent(o.target)
        starts.append(math.hypot(a.x - t.x, a.y - t.y))
        original(world, a, o)
    ai._start_attack = spy
    w.run(400)
    assert starts and max(starts) < lim


def test_fear_floor_only_changes_the_brave():
    def worth(floor):
        cfg = load_config("ai_thief")
        cfg["value"]["fear_floor"] = floor
        w, ai = World(seed=1), ThiefAI(cfg)
        return {a.personality.type_name: ai._worth(a, 40000) for a in w.thieves()}
    before, after = worth(0.0), worth(0.2)
    assert after["Agresif"] < before["Agresif"]                # korkusu 0,04: tabana çıkar
    assert after["Güvenli"] == before["Güvenli"] and after["Pusucu"] == before["Pusucu"]


def test_changes_apply_and_reject_typos():
    cfgs = load_world_configs(False)
    for name, sc in load_config("balance")["sweeps"].items():
        for ch in sc.get("variants", {}).values():
            apply_changes(copy.deepcopy(cfgs), ch.items())
    with pytest.raises(ValueError):
        apply_changes(cfgs, [("ai_police.alarm.max_responder", 2)])


# --- istatistik -----------------------------------------------------------
def test_t_quantile_and_mean_ci():
    for df, want in [(3, 3.182), (5, 2.571), (10, 2.228), (30, 2.042), (99, 1.984)]:
        assert t95(df) == pytest.approx(want, rel=0.005)
    e = mean_ci([1, 2, 3, 4, 5])
    assert e.mean == 3 and e.half == pytest.approx(2.776 * math.sqrt(2.5 / 5), rel=0.005)
    assert mean_ci([4]).half == math.inf and mean_ci([]).n == 0


def test_wilson():
    assert wilson(0, 0) is None
    p, lo, hi = wilson(5, 10)
    assert (p, round(lo, 3), round(hi, 3)) == (0.5, 0.237, 0.763)
    assert wilson(0, 10)[1] == pytest.approx(0) and wilson(0, 10)[2] > 0.2


def _rows(data):
    """data: seed -> {kişilik: [güvene alınan, ...]}"""
    return [{"roster": "R", "t": 600, "team": "thief", "seed": s, "type": typ, "banked": v,
             "level2_time": None if v < 100 else 50.0}
            for s, d in data.items() for typ, vs in d.items() for v in vs]


def test_match_is_the_unit_not_the_agent():
    r = Results(_rows({1: {"A": [10, 10, 10]}, 2: {"A": [20, 20, 20]}}))
    e = r.est("R", 600, "thief", "A", "banked")
    assert e.n == 2 and e.mean == 15 and e.half == pytest.approx(12.706 * 5, rel=0.01)


def test_leaders_clear_and_unclear():
    clear = Results(_rows({s: {"A": [100 + s], "B": [50 + s]} for s in range(5)}))
    assert clear.leaders("R", 600) == ["A"]
    mixed = Results(_rows({s: {"A": [100 if s % 2 else 40], "B": [60]} for s in range(6)}))
    assert set(mixed.leaders("R", 600)) == {"A", "B"}
    share, med = clear.level2("R", 600, "thief", "A")
    assert share.mean == 1 and med == 50


# --- rapor ----------------------------------------------------------------
def test_command_line_writes_report(tmp_path, capsys):
    import main_balance
    main_balance.main(["--sweep", "polis", "--runs", "2", "--seconds", "60", "--workers", "1",
                       "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "Güvenli" in out and "Kovalayan" in out
    assert {p.name for p in tmp_path.iterdir()} == {"maclar.csv", "ozet.csv", "rapor.html",
                                                     "ayarlar.json"}
    csv = (tmp_path / "maclar.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(csv) == 1 + 4 * 2 * 13
    html = (tmp_path / "rapor.html").read_text(encoding="utf-8")
    assert "<svg" in html and "http" not in html and not re.search(r"\bnan\b", html)
