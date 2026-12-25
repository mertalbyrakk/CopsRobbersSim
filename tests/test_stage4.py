"""4. aşama testleri: çatışma, tutuklanma, polis yapay zekası, hırsızın savaş-kaç kararı."""
import time

import pytest

from sim import robbery
from sim.agent import DOWN, IDLE, JAILED, MOVING, POLICE, THIEF, WAITING
from sim.ai_police import PoliceAI
from sim.ai_thief import ThiefAI
from sim.config import load_config
from sim.controllers import Controller
from sim.inventory import LEGENDARY, RARE, Key
from sim.world import World

DT = 0.05


class Idle(Controller):
    def on_idle(self, world, agent):
        agent.wait_for(1e9)


def arena(thief_ctrl=None, police_ctrl=None, combat_cfg=None, police=None):
    """Herkes hareketsiz ve haritadan uzakta; testte istediklerimizi sahneye alırız."""
    pers = load_config("personalities")
    pers["police_roster"] = police or pers["police_roster"]
    w = World(seed=3, controllers={THIEF: thief_ctrl or Idle(), POLICE: police_ctrl or Idle()},
              combat_cfg=combat_cfg, personalities_cfg=pers)
    for a in w.agents:
        a.go_out(1e9)
    return w


def bring(w, a, x, y, node=None):
    """Ajanı sahneye alır: verilen düğümde (yoksa en yakın düğümde) bekler, konumu x,y."""
    if node is None:
        node = min(w.graph.nodes.values(), key=lambda n: (n.x - x) ** 2 + (n.y - y) ** 2).id
    a.place_at(w.graph, node)
    a.x, a.y = x, y
    a.state = WAITING
    a.wait = 1e9
    return a


def cop(w, i=0):
    return [a for a in w.agents if a.team == POLICE][i]


def thief(w, i=0):
    return w.thieves()[i]


def ticks(w, seconds):
    for _ in range(int(round(seconds / DT))):
        w.tick(DT)


# --- çatışma matematiği ------------------------------------------------
def test_power_and_range_from_config():
    w = arena()
    t, p = thief(w), cop(w)
    assert w.combat.power(t) == 10 and w.combat.power(p) == 14
    assert w.combat.range(t) == 50 and w.combat.range(p) == 50
    t.level, t.weapon_level, t.armor_level = 2, 2, 2
    assert w.combat.power(t) == 25 and w.combat.range(t) == 65   # tam donanımlı level 2


def test_one_on_one_damage_split():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 540, 500)
    t.civilian = False
    ticks(w, 1.0)
    assert 100 - t.hp == pytest.approx(25 * 14 / 24, rel=0.02)
    assert 100 - p.hp == pytest.approx(25 * 10 / 24, rel=0.02)


def test_numbers_add_up_two_cops():
    w = arena()
    t = bring(w, thief(w), 500, 500)
    p1, p2 = bring(w, cop(w, 0), 530, 500), bring(w, cop(w, 1), 470, 510)
    t.civilian = False
    ticks(w, 1.0)
    assert 100 - t.hp == pytest.approx(25 * 28 / 38, rel=0.02)       # dokümandaki %53
    assert (100 - p1.hp) + (100 - p2.hp) == pytest.approx(25 * 10 / 38, rel=0.02)


def test_longer_range_fires_first():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 560, 500)
    t.civilian, t.weapon_level = False, 2                          # menzil 65 > 50
    ticks(w, 1.0)
    assert p.hp < 100 and t.hp == 100


def test_civilians_are_not_attacked():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 520, 500)
    assert t.civilian
    ticks(w, 2.0)
    assert t.hp == 100 and p.hp == 100 and not w.combat.shots


def test_leaving_range_ends_fight_and_hp_regenerates():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 540, 500)
    t.civilian = False
    ticks(w, 1.0)
    hp = t.hp
    t.x = 700                                                     # menzilden çıktı
    ticks(w, 2.0)
    assert t.hp == pytest.approx(hp)                              # hasar yok, henüz dolmadı
    ticks(w, 5.0)
    assert t.hp > hp                                              # 5 sn sonra dolmaya başladı


def test_predict_win():
    w = arena()
    t, p1, p2 = thief(w), cop(w, 0), cop(w, 1)
    assert w.combat.predict_win(t, [], [p1]) == pytest.approx((14.58 / 10.42) ** -1 * 1.0, rel=0.02)
    assert w.combat.predict_win(t, [], [p1, p2]) < w.combat.predict_win(t, [], [p1])
    assert w.combat.predict_win(p1, [], [t]) > 1


# --- tutuklanma ve polisin yenilmesi -----------------------------------
def test_arrest_confiscates_and_jails():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 540, 500)
    t.civilian = False
    t.inv.goods, t.inv.cash, t.inv.combo = 12000, 8000, 4
    t.inv.goods_income, t.inv.cash_income = 12000, 8000
    t.inv.keys += [Key(RARE, "Otel"), Key(LEGENDARY)]
    t.hp = 5
    ticks(w, 0.5)
    assert t.state == JAILED and not t.visible
    assert t.inv.goods == 0 and t.inv.cash == 0 and t.inv.keys == [] and t.inv.combo == 0
    assert t.inv.keys_lost == 2 and t.inv.arrested == 1
    assert p.inv.arrest_income == pytest.approx(10000) and p.inv.arrests == 1
    assert t.node == w.graph.venue_by_name["Karakol"].node
    assert any(e.kind == "arrest" for e in w.events)
    ticks(w, 15.1)
    assert t.state != JAILED and t.civilian and t.hp == 100


def test_arrest_during_robbery_frees_venue_without_loot():
    w = arena()
    t = thief(w)
    t.place_at(w.graph, w.graph.venue_by_name["Otel"].node)
    t.state = IDLE
    assert robbery.start_robbery(w, t)
    p = bring(w, cop(w), t.x + 30, t.y)
    t.hp = 3
    ticks(w, 0.5)
    assert t.state == JAILED and t.inv.goods == 0
    assert w.venue_states["Otel"].robber is None


def test_thief_beats_cop():
    w = arena()
    t, p = bring(w, thief(w), 500, 500), bring(w, cop(w), 540, 500)
    t.civilian = False
    p.hp = 3
    ticks(w, 0.5)
    assert p.state == DOWN and not p.visible and t.inv.police_beaten == 1
    assert t.visible and t.state != JAILED
    ticks(w, 10.1)
    assert p.state != DOWN and p.hp == 100


# --- polis yapay zekası ------------------------------------------------
def test_radio_shares_sightings():
    w = arena(police_ctrl=PoliceAI())
    t = thief(w)
    n = w.graph.nodes[w.graph.venue_by_name["Mücevherci"].node]
    bring(w, t, n.x, n.y, n.id)
    t.civilian = False
    seer = bring(w, cop(w, 0), n.x + 100, n.y)                     # görür (150 içinde)
    far = cop(w, 1)
    far.place_at(w.graph, w.exit_nodes[1])
    far.state = IDLE
    ticks(w, 0.5)
    assert t.id in w.radio
    # uzaktaki polis bizzat görmeden kovalamaya karar verebilir
    opts = w.controllers[POLICE].options(w, far)
    assert any(o.kind == "chase" and o.target == t.id for o in opts)


def test_police_respond_to_alarm():
    w = arena(police_ctrl=PoliceAI())
    t = thief(w)
    t.place_at(w.graph, w.graph.venue_by_name["Merkez bankası"].node)
    t.state = IDLE
    t.inv.keys.append(Key(LEGENDARY))
    assert robbery.start_robbery(w, t)
    k = cop(w, 0)                                                 # Kovalayan
    k.place_at(w.graph, w.graph.venue_by_name["Satış 3"].node)
    k.state = IDLE
    ticks(w, 0.2)
    assert k.memory["plan"][0] in ("alarm", "chase")


def test_exit_holder_goes_to_exit():
    w = arena(police_ctrl=PoliceAI(), police={"Çıkış tutan": 2})
    h = next(a for a in w.agents if a.team == POLICE and a.personality.type_name == "Çıkış tutan")
    h.place_at(w.graph, w.graph.venue_by_name["Karakol"].node)
    h.state = IDLE
    ticks(w, 0.2)
    assert h.memory["plan"][0] == "hold"
    ticks(w, 30)
    assert w.graph.nodes[h.node].kind == "cikis"


# --- hırsız: savaş mı kaç mı -------------------------------------------
def _thief_meets_cop(type_name):
    w = arena(thief_ctrl=ThiefAI())
    t = next(a for a in w.thieves() if a.personality.type_name == type_name)
    n = w.graph.nodes[w.graph.venue_by_name["Otel"].node]
    t.place_at(w.graph, n.id)
    t.state = IDLE
    t.civilian = False
    t.inv.goods = 9000
    p = bring(w, cop(w), n.x + 45, n.y)
    ticks(w, 1.0)
    return w, t


def test_aggressive_stands_and_fights_full_hp_cop():
    w, t = _thief_meets_cop("Agresif")
    assert t.memory.get("stance") == "fight"


def test_safe_thief_flees():
    w, t = _thief_meets_cop("Güvenli")
    assert t.memory.get("stance") == "flight"
    assert t.state in (MOVING, JAILED) or t.memory.get("plan", (None,))[0] == "flee"


# --- bütün maç ---------------------------------------------------------
def test_full_game_with_police():
    totals = {"arrest": 0, "police_down": 0}
    for seed in range(3):
        w = World(seed=seed)
        t0 = time.perf_counter()
        w.run(600)
        assert time.perf_counter() - t0 < 5.0
        for k in totals:
            totals[k] += w.event_counts[k]
        cops = [a for a in w.agents if a.team == POLICE]
        lost_by_arrest = sum(a.inv.lost_to_police for a in w.thieves())
        assert sum(c.inv.arrest_income for c in cops) == pytest.approx(0.5 * lost_by_arrest, abs=1e-6)
        for a in w.thieves():
            assert a.inv.total_banked + a.inv.cash == pytest.approx(a.inv.cash_income - a.inv.cash_lost, abs=1e-6)
            assert a.inv.goods == pytest.approx(a.inv.goods_income - a.inv.goods_sold - a.inv.goods_lost, abs=1e-6)
    assert totals["arrest"] > 10


def test_deterministic_with_police():
    a, b = World(seed=8), World(seed=8)
    a.run(300)
    b.run(300)
    assert [e.text for e in a.events] == [e.text for e in b.events]
