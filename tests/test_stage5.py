"""5. aşama testleri: gizlenme, pusu bonusu, hırsız-hırsız çatışması, ölüm ve devir,
çıkarım, saldırı ve pusu kararları, tecrübeden öğrenilen risk."""
import pytest

from sim import robbery
from sim.agent import IDLE, OUT, POLICE, THIEF, WAITING
from sim.ai_thief import ThiefAI
from sim.config import load_config
from sim.controllers import Controller
from sim.inventory import LEGENDARY, RARE, Key
from sim.personality import ThiefPersonality
from sim.senses import perceive
from sim.world import World

DT = 0.05
TYPES = load_config("personalities")["thief_types"]


def pers(name):
    v = TYPES[name]
    return ThiefPersonality(name, v["risk_tolerance"], v["aggression"], v["patience"], v["greed"])


class Idle(Controller):
    def on_idle(self, world, agent):
        agent.wait_for(1e9)


def arena(thief_ctrl=None):
    w = World(seed=5, controllers={THIEF: thief_ctrl or Idle(), POLICE: Idle()})
    for a in w.agents:
        a.go_out(1e9)
    return w


def bring(w, a, x, y):
    node = min(w.graph.nodes.values(), key=lambda n: (n.x - x) ** 2 + (n.y - y) ** 2).id
    a.place_at(w.graph, node)
    a.x, a.y = x, y
    a.state, a.wait = WAITING, 1e9
    return a


def ticks(w, seconds):
    for _ in range(int(round(seconds / DT))):
        w.tick(DT)


def two_thieves(w, dist=40):
    a, b = w.thieves()[0], w.thieves()[1]
    bring(w, a, 500, 500)
    bring(w, b, 500 + dist, 500)
    a.civilian = b.civilian = False
    return a, b


# --- gizlenme ve pusu --------------------------------------------------
def test_concealed_agent_is_hidden_until_close():
    w = arena()
    a, b = two_thieves(w, dist=100)
    b.concealed = True
    assert not [p for p in perceive(w, a, 150, 300) if p.other == b.id]
    b.x = 540                                                 # 40 birim: conceal_dist içinde
    assert [p for p in perceive(w, a, 150, 300) if p.other == b.id]


def test_police_cannot_shoot_what_it_cannot_see():
    w = arena()
    t = bring(w, w.thieves()[0], 500, 500)
    p = bring(w, next(x for x in w.agents if x.team == POLICE), 548, 500)   # menzil 50, gizlilik 45
    t.civilian, t.concealed = False, True
    ticks(w, 0.5)
    assert t.hp == 100 and p.hp == 100


def test_thieves_fight_only_after_attack_is_declared():
    w = arena()
    a, b = two_thieves(w)
    ticks(w, 1.0)
    assert a.hp == 100 and b.hp == 100
    w.hostile_pairs.add(frozenset((a.id, b.id)))
    ticks(w, 1.0)
    assert a.hp < 100 and b.hp < 100


def test_ambush_bonus_from_concealment():
    w = arena()
    a, b = two_thieves(w)
    a.concealed = True
    w.hostile_pairs.add(frozenset((a.id, b.id)))
    ticks(w, 1.0)
    assert not a.concealed and a.inv.ambushes == 1
    # 15 * 10 = pusucu 15, kurban 10 güç: kurban saniyede 25*15/25 = 15 hasar alır
    assert 100 - b.hp == pytest.approx(15.0, rel=0.03)
    assert 100 - a.hp == pytest.approx(10.0, rel=0.03)
    ticks(w, 3.0)                                             # bonus bitti
    assert w.combat.power(a) == 10


def test_disengage_when_far():
    w = arena()
    a, b = two_thieves(w)
    w.hostile_pairs.add(frozenset((a.id, b.id)))
    b.x = 500 + 200
    ticks(w, 0.1)
    assert not w.hostile_pairs


# --- ölüm ve devir ------------------------------------------------------
def test_kill_transfers_loot_keys_and_better_gear():
    w = arena()
    a, b = two_thieves(w)
    b.inv.goods, b.inv.cash = 9000, 4000
    b.inv.goods_income, b.inv.cash_income = 9000, 4000
    b.inv.keys += [Key(RARE, "Otel"), Key(LEGENDARY)]
    b.weapon_level, b.armor_level = 2, 2
    b.hp = 2
    w.hostile_pairs.add(frozenset((a.id, b.id)))
    ticks(w, 0.3)
    assert b.state == OUT and b.inv.deaths == 1
    assert a.inv.goods == 9000 and a.inv.cash == 4000 and a.inv.loot_taken == 13000
    assert {k.kind for k in a.inv.keys} == {RARE, LEGENDARY}
    assert (a.weapon_level, a.armor_level) == (2, 2)          # üst ekipmanı kullanır
    assert (b.weapon_level, b.armor_level) == (1, 0)          # ölen yeniden almalı
    assert a.inv.kills == 1 and not a.civilian
    assert not w.hostile_pairs
    for x in (a, b):                                          # muhasebe tutuyor
        assert x.inv.goods == pytest.approx(x.inv.goods_income - x.inv.goods_sold - x.inv.goods_lost)
        assert x.inv.cash == pytest.approx(x.inv.cash_income - x.inv.cash_lost)
    ticks(w, 4.1)
    assert b.visible and b.civilian and b.hp == 100


def test_killing_during_robbery_frees_venue():
    w = arena()
    a, b = w.thieves()[0], w.thieves()[1]
    b.place_at(w.graph, w.graph.venue_by_name["Kafe"].node)
    b.state = IDLE
    assert robbery.start_robbery(w, b)
    bring(w, a, b.x + 30, b.y)
    a.civilian = False
    b.hp = 1
    w.hostile_pairs.add(frozenset((a.id, b.id)))
    ticks(w, 0.3)
    assert b.state == OUT and w.venue_states["Kafe"].robber is None


# --- yapay zeka ---------------------------------------------------------
def _ai_world():
    ai = ThiefAI()
    return arena(thief_ctrl=ai), ai


def test_inference_from_seeing_a_robbery():
    w, ai = _ai_world()
    a, b = w.thieves()[0], w.thieves()[1]
    b.place_at(w.graph, w.graph.venue_by_name["Otel"].node)
    b.state = IDLE
    robbery.start_robbery(w, b)
    bring(w, a, b.x + 100, b.y)
    ai._sense(w, a)
    assert a.memory["intel"][b.id]["susp"] == 18000
    ai._sense(w, a)                                           # aynı soygun iki kez sayılmaz
    assert a.memory["intel"][b.id]["susp"] == 18000


def _seen_loaded_target(attacker_type):
    w, ai = _ai_world()
    a, b = w.thieves()[0], w.thieves()[1]
    a.personality = pers(attacker_type)
    bring(w, a, 500, 500)
    bring(w, b, 600, 500)
    b.civilian = False
    b.hp = 40                                                 # yaralı hedef
    a.memory["intel"] = {b.id: {"susp": 30000, "jobs": set(), "rush": False, "t": w.time}}
    a.memory["seen"] = {b.id: ("thief", b.x, b.y, w.time)}
    return w, ai, a, b


def test_aggressive_attacks_loaded_wounded_target():
    w, ai, a, b = _seen_loaded_target("Agresif")
    attacks = [o for o in ai.options(w, a) if o.kind == "attack"]
    assert attacks and attacks[0].target == b.id
    assert ai.options(w, a)[0].kind == "attack"


def test_safe_thief_does_not_bother():
    w, ai, a, b = _seen_loaded_target("Güvenli")
    best = ai.options(w, a)[0]
    assert best.kind != "attack"


def test_empty_looking_target_is_not_attacked():
    w, ai, a, b = _seen_loaded_target("Agresif")
    a.memory["intel"][b.id]["susp"] = 0
    assert not [o for o in ai.options(w, a) if o.kind == "attack"]


def test_patient_ambusher_prefers_ambush_spots():
    w, ai = _ai_world()
    a = w.thieves()[0]
    rel = {}
    for name in ("Pusucu", "Güvenli"):
        a.personality = pers(name)
        a.place_at(w.graph, w.graph.venue_by_name["Satış 2"].node)
        a.state = IDLE
        opts = ai.options(w, a)
        amb = max(o.score for o in opts if o.kind == "ambush")
        rob = max(o.score for o in opts if o.kind == "rob")
        rel[name] = amb / rob
    assert rel["Pusucu"] > 2 * rel["Güvenli"]


def test_ambusher_fires_when_target_walks_in():
    w, ai = _ai_world()
    a, b = w.thieves()[0], w.thieves()[1]
    a.personality = pers("Pusucu")
    bring(w, a, 500, 500)
    a.concealed = True
    bring(w, b, 540, 500)
    b.civilian = False
    a.memory["intel"] = {b.id: {"susp": 25000, "jobs": set(), "rush": True, "t": w.time}}
    ticks(w, 1.0)
    assert a.inv.ambushes == 1
    assert frozenset((a.id, b.id)) in w.hostile_pairs or b.state == OUT


def test_hazard_is_learned_from_losses():
    ai = ThiefAI()
    w = arena(thief_ctrl=ai)
    a = w.thieves()[0]
    h0 = ai.base_hazard(a)
    assert h0 == pytest.approx(ai.cfg["risk"]["base_hazard"])
    a.inv.arrested, a.inv.deaths = 2, 1
    a.memory["carry_time"] = 180
    assert ai.base_hazard(a) > 5 * h0


# --- bütün maç ---------------------------------------------------------
def test_full_game_has_kills_and_ambushes():
    kills = ambushes = 0
    for seed in range(4):
        w = World(seed=seed)
        w.run(600)
        kills += w.event_counts["kill"]
        ambushes += w.event_counts["ambush"]
        for a in w.thieves():
            i = a.inv
            assert i.total_banked + i.cash == pytest.approx(i.cash_income - i.cash_lost, abs=1e-6)
            assert i.goods == pytest.approx(i.goods_income - i.goods_sold - i.goods_lost, abs=1e-6)
        assert all(a.hp > 0 or not a.visible for a in w.agents)
    assert kills > 5 and ambushes > 0
