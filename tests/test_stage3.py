"""3. aşama testleri: kişilikler, fayda puanlaması, algı, kaçış, mesafe tablosu."""
import math
import random
import time

import pytest

from sim import robbery
from sim.agent import ACTING, IDLE, MOVING, POLICE, THIEF
from sim.ai_thief import ThiefAI
from sim.config import load_config
from sim.controllers import Controller
from sim.inventory import LEGENDARY, Key
from sim.pathfinding import astar, path_length
from sim.personality import ThiefPersonality
from sim.world import World

TYPES = load_config("personalities")["thief_types"]


def pers(name):
    v = TYPES[name]
    return ThiefPersonality(name, v["risk_tolerance"], v["aggression"], v["patience"], v["greed"])


class Idle(Controller):
    def on_idle(self, world, agent):
        agent.wait_for(1e9)


@pytest.fixture
def setup():
    """Herkes hareketsiz; yapay zekayı elle çağırıyoruz."""
    w = World(seed=2, controllers={THIEF: Idle(), POLICE: Idle()})
    return w, ThiefAI()


def put(w, a, node):
    a.node, a.edge, a.route, a.state = node, None, [], IDLE
    a.update_position(w.graph)


def far_away_police(w):
    for p in w.agents:
        if p.team == POLICE:
            put(w, p, w.exit_nodes[0])


def best(ai, w, a):
    return ai.options(w, a)[0]


def score_of(ai, w, a, kind, venue):
    return next(o.score for o in ai.options(w, a) if o.kind == kind and o.venue == venue)


# --- kadro ---------------------------------------------------------------
def test_roster_from_config():
    w = World(seed=1)
    names = [a.name for a in w.thieves()]
    assert names == ["Güvenli-1", "Güvenli-2", "Güvenli-3", "Agresif-1", "Agresif-2",
                     "Agresif-3", "Pusucu-1", "Pusucu-2"]
    assert all(a.personality is not None for a in w.thieves())
    assert w.thieves()[0].personality.risk_tolerance == 0.2


def test_custom_mixed_personality():
    cfg = load_config("personalities")
    cfg["thief_types"]["Karma"] = {"risk_tolerance": 0.6, "aggression": 0.7, "patience": 0.8, "greed": 0.5}
    cfg["thief_roster"] = {"Karma": 2, "Agresif": 1}
    w = World(seed=1, personalities_cfg=cfg)
    assert [a.name for a in w.thieves()] == ["Karma-1", "Karma-2", "Agresif-1"]
    w.run(60)


# --- mesafe tablosu ----------------------------------------------------
def test_distance_cache_matches_astar_and_invalidates():
    w = World(seed=1)
    rng = random.Random(4)
    ids = list(w.graph.nodes)
    for _ in range(200):
        s, t = rng.sample(ids, 2)
        p = astar(w.graph, s, t)
        assert w.dist.get(s, t) == pytest.approx(path_length(w.graph, p))
    otel = w.graph.venue_by_name["Otel"].node
    bank = w.graph.venue_by_name["Merkez bankası"].node
    before = w.dist.get(otel, bank)
    w.toggle_bridge(next(i for i, g in enumerate(w.graph.bridges) if g.name == "Üst köprü"))
    assert w.dist.get(otel, bank) > before
    w.toggle_all_bridges()
    assert math.isinf(w.dist.get(otel, bank))


# --- fayda puanlaması --------------------------------------------------
def test_civilian_with_nothing_wants_to_rob(setup):
    w, ai = setup
    far_away_police(w)
    for name in ("Güvenli", "Agresif", "Pusucu"):
        a = w.thieves()[0]
        a.personality = pers(name)
        put(w, a, w.graph.venue_by_name["Otel"].node)
        assert best(ai, w, a).kind == "rob"


def test_safe_banks_early_aggressive_keeps_robbing(setup):
    w, ai = setup
    far_away_police(w)
    a = w.thieves()[0]
    put(w, a, w.graph.venue_by_name["Mücevherci"].node)
    a.inv.goods, a.inv.combo, a.civilian = 45000, 4, False
    a.personality = pers("Güvenli")
    assert best(ai, w, a).kind == "bank"
    a.personality = pers("Agresif")
    assert best(ai, w, a).kind == "rob"


def test_greed_prefers_big_targets(setup):
    w, ai = setup
    far_away_police(w)
    a = w.thieves()[0]
    put(w, a, w.graph.venue_by_name["Mücevherci"].node)
    ratios = {}
    for name in ("Güvenli", "Agresif"):
        a.personality = pers(name)
        ratios[name] = score_of(ai, w, a, "rob", "Otel") / score_of(ai, w, a, "rob", "Kafe")
    assert ratios["Agresif"] > ratios["Güvenli"]


def test_patience_tolerates_waiting(setup):
    w, ai = setup
    far_away_police(w)
    a, b = w.thieves()[0], w.thieves()[1]
    otel = w.graph.venue_by_name["Otel"].node
    put(w, a, otel)
    # başkası az önce soydu ve hırsız bunu görüyor (Otel'in dibinde)
    w.venue_states["Otel"].last_robbed_at = w.time
    w.venue_states["Otel"].last_by[b.id] = w.time
    rel = {}
    for name in ("Agresif", "Pusucu"):
        a.personality = pers(name)
        ai._sense(w, a)
        o = next(o for o in ai.options(w, a) if o.venue == "Otel")
        assert o.wait == pytest.approx(20.0, abs=0.1)
        top_other = next(x for x in ai.options(w, a) if x.venue != "Otel")
        rel[name] = o.score / top_other.score
    assert rel["Pusucu"] > rel["Agresif"]


def test_seen_police_lowers_target_score(setup):
    w, ai = setup
    far_away_police(w)
    a = w.thieves()[0]
    a.personality = pers("Güvenli")
    put(w, a, w.graph.venue_by_name["Kafe"].node)
    base = score_of(ai, w, a, "rob", "Otel")
    n = w.graph.nodes[w.graph.venue_by_name["Otel"].node]
    a.memory["seen"] = {99: ("police", n.x, n.y, w.time)}
    assert score_of(ai, w, a, "rob", "Otel") < base * 0.9


def test_alarm_scares_safe_more_than_aggressive(setup):
    w, ai = setup
    far_away_police(w)
    a = w.thieves()[0]
    put(w, a, w.graph.venue_by_name["Karakol"].node)
    drops = {}
    for name in ("Güvenli", "Agresif"):
        a.personality = pers(name)
        w.alarms.clear()
        before = score_of(ai, w, a, "rob", "Pansiyon")
        w.alarms["Sanat galerisi"] = w.thieves()[1].id
        drops[name] = score_of(ai, w, a, "rob", "Pansiyon") / before
    w.alarms.clear()
    assert drops["Güvenli"] < drops["Agresif"] < 1.0


def test_legendary_key_holder_targets_bank_or_gallery(setup):
    w, ai = setup
    far_away_police(w)
    a = w.thieves()[3]
    a.personality = pers("Agresif")
    put(w, a, w.graph.venue_by_name["Satış 3"].node)
    a.inv.keys.append(Key(LEGENDARY))
    assert best(ai, w, a).kind != "legendary"          # level 1: polisten zayıf, önce güçlenir
    a.level = a.weapon_level = 2
    assert best(ai, w, a).kind == "legendary"


# --- bilgi -------------------------------------------------------------
def test_remote_cooldowns_are_unknown_until_seen(setup):
    w, ai = setup
    a, b = w.thieves()[0], w.thieves()[1]
    a.personality = pers("Güvenli")
    put(w, a, w.graph.venue_by_name["Zırhçı"].node)          # sağ adanın güneyi
    w.venue_states["Villa 1"].last_robbed_at = w.time        # sol adanın kuzeyi
    w.venue_states["Villa 1"].last_by[b.id] = w.time
    ai._sense(w, a)
    assert ai._block_left(w, a, "Villa 1") == 0.0            # uzakta, bilmiyor
    put(w, a, w.graph.venue_by_name["Villa 1"].node)
    ai._sense(w, a)
    assert ai._block_left(w, a, "Villa 1") == pytest.approx(20.0, abs=0.1)
    put(w, a, w.graph.venue_by_name["Zırhçı"].node)
    ai._sense(w, a)
    assert ai._block_left(w, a, "Villa 1") > 19.0            # gördüğünü hatırlıyor


# --- kaçış -------------------------------------------------------------
def _robbing_thief_with_police(name, police_dists):
    w = World(seed=2, controllers={THIEF: ThiefAI(), POLICE: Idle()})
    a = w.thieves()[0]
    a.personality = pers(name)
    for o in w.thieves()[1:]:
        o.go_out(1e9)                                        # diğer hırsızlar ortadan kalksın
    put(w, a, w.graph.venue_by_name["Otel"].node)
    assert robbery.start_robbery(w, a)
    cop = next(p for p in w.agents if p.team == POLICE)
    for p in w.agents:
        if p.team == POLICE and p is not cop:
            p.go_out(1e9)
    n = w.graph.nodes[a.node]
    for d in police_dists:                                   # polis kuzeyden yaklaşıyor
        cop.x, cop.y = n.x, n.y - d
        for _ in range(int(0.6 / w.cfg["tick_dt"])):
            w.tick()
    return w, a


def test_safe_thief_aborts_and_flees_from_approaching_police():
    w, a = _robbing_thief_with_police("Güvenli", [140, 100, 60, 40])
    assert a.inv.aborted == 1
    assert a.state == MOVING and a.memory["plan"][0] == "flee"
    assert a.inv.goods > 0                                   # yarım ganimet kaldı
    assert w.event_counts["flee"] == 1


def test_aggressive_thief_keeps_robbing():
    w, a = _robbing_thief_with_police("Agresif", [140, 100, 60, 40])
    assert a.state == ACTING and a.inv.aborted == 0


def test_receding_police_does_not_cause_flee():
    w, a = _robbing_thief_with_police("Güvenli", [70, 90, 120, 140])
    assert a.state == ACTING and a.inv.aborted == 0


# --- bütün maç ---------------------------------------------------------
def test_full_game_personalities_differ_and_no_dithering():
    banked = {"Güvenli": [], "Agresif": []}
    thinks = switches = 0
    for seed in range(4):
        w = World(seed=seed)
        w.run(600)
        for a in w.thieves():
            if a.personality.type_name in banked:
                banked[a.personality.type_name].append(a.inv.total_banked)
            thinks += a.memory.get("thinks", 0)
            switches += a.memory.get("switches", 0)
    # 4. aşamadan beri polis tutukluyor: iki kişilik de para kazanabilmeli
    assert sum(banked["Agresif"]) > 0 and sum(banked["Güvenli"]) > 0
    assert switches / thinks < 0.25, (switches, thinks)


def test_ai_is_fast_enough_for_batch_runs():
    w = World(seed=1)
    t = time.perf_counter()
    w.run(600)
    assert time.perf_counter() - t < 3.0
