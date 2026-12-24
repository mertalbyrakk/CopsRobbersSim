"""2. aşama testleri: soygun, bekleme süreleri, anahtar, kasa, kombo, satış, çıkış."""
import random

import pytest

from sim import robbery
from sim.agent import ACTING, IDLE, OUT, POLICE, THIEF
from sim.config import load_config
from sim.controllers import Controller
from sim.inventory import LEGENDARY, RARE, Key
from sim.world import World


class Idle(Controller):
    """Hiçbir şey yapmayan kontrolcü: testte karakterleri elle yönetiriz."""

    def on_idle(self, world, agent):
        agent.wait_for(1e9)


def make_world(rules_patch=None, **kw):
    rules = load_config("rules")
    for k, v in (rules_patch or {}).items():
        rules[k] = v
    return World(seed=1, rules_cfg=rules, controllers={THIEF: Idle(), POLICE: Idle()}, **kw)


def place(world, agent, venue_name):
    """Ajanı mekan düğümüne ışınlar."""
    agent.node = world.graph.venue_by_name[venue_name].node
    agent.edge, agent.route = None, []
    agent.state = IDLE
    agent.update_position(world.graph)


def run_until_done(world, agent, limit=500.0):
    t = 0.0
    while agent.state == ACTING and t < limit:
        world.tick()
        t += world.cfg["tick_dt"]
    return t


@pytest.fixture
def w():
    return make_world()


def thief(w, i=0):
    return w.thieves()[i]


def test_venue_config_matches_graph(w):
    assert len(w.rules.specs) == 17
    assert set(w.rules.legendary_venues) == {"Merkez bankası", "Sanat galerisi"}
    assert len(w.rules.vault_venues) == 15
    assert "Satış 1" not in w.rules.specs and "Karakol" not in w.rules.specs


def test_robbery_takes_configured_time_and_pays_goods(w):
    a = thief(w)
    place(w, a, "Otel")
    assert a.civilian
    assert robbery.start_robbery(w, a)
    assert not a.civilian
    t = run_until_done(w, a)
    assert t == pytest.approx(35.0, abs=0.06)
    assert a.inv.goods == 18000 and a.inv.cash == 0
    assert a.inv.combo == 1 and a.inv.robberies == 1


def test_cooldowns_other_20_same_90(w):
    a, b = thief(w, 0), thief(w, 1)
    place(w, a, "Kafe")
    place(w, b, "Kafe")
    robbery.start_robbery(w, a)
    assert not robbery.can_rob(w, b, "Kafe")[0]   # aynı anda tek soyguncu
    run_until_done(w, a)
    assert not robbery.can_rob(w, b, "Kafe")[0]
    w.time += 20.01
    assert robbery.can_rob(w, b, "Kafe")[0]       # başkası 20 sn sonra
    assert not robbery.can_rob(w, a, "Kafe")[0]   # aynı hırsız 90 sn dolmadan
    w.time += 70
    assert robbery.can_rob(w, a, "Kafe")[0]


def test_same_thief_must_wait_even_if_other_robbed_later(w):
    a, b = thief(w, 0), thief(w, 1)
    w.venue_states["Kafe"].last_by[a.id] = 0.0
    w.venue_states["Kafe"].last_robbed_at = 0.0
    w.time = 50.0
    w.venue_states["Kafe"].last_by[b.id] = 50.0
    w.venue_states["Kafe"].last_robbed_at = 50.0
    w.time = 85.0
    assert w.rules.cooldown_left(w.venue_states["Kafe"], a.id, w.time) == pytest.approx(5.0)


@pytest.mark.parametrize("combo,bonus", [(0, 0), (2, 0), (3, .10), (5, .10), (6, .20),
                                         (8, .30), (10, .30), (11, .50), (20, .50)])
def test_combo_table(w, combo, bonus):
    assert w.rules.combo_bonus(combo) == pytest.approx(bonus)


def test_sale_applies_combo_bonus_and_resets(w):
    a = thief(w)
    a.inv.goods, a.inv.combo = 10000, 6
    place(w, a, "Satış 3")
    assert robbery.start_sell(w, a)
    run_until_done(w, a)
    assert a.inv.cash == pytest.approx(12000)
    assert a.inv.goods == 0 and a.inv.combo == 0


def test_sale_only_at_sales_point(w):
    a = thief(w)
    a.inv.goods = 5000
    place(w, a, "Otel")
    assert not robbery.start_sell(w, a)


def test_rare_key_belongs_to_another_vault_venue():
    w = make_world()
    w.rules.specs["Kafe"] = w.rules.specs["Kafe"].__class__(
        **{**w.rules.specs["Kafe"].__dict__, "rare_key_p": 1.0})
    a = thief(w)
    for i in range(30):
        place(w, a, "Kafe")
        w.venue_states["Kafe"] = w.venue_states["Kafe"].__class__("Kafe")
        robbery.start_robbery(w, a)
        run_until_done(w, a)
    assert len(a.inv.keys) == 30
    assert all(k.kind == RARE and k.venue != "Kafe" and k.venue in w.rules.vault_venues
               for k in a.inv.keys)
    assert len({k.venue for k in a.inv.keys}) > 5   # rastgele dağılıyor


def test_vault_needs_matching_key_pays_cash_and_consumes_key(w):
    a = thief(w)
    place(w, a, "Otel")
    assert not robbery.start_vault(w, a)
    a.inv.keys.append(Key(RARE, "Eczane"))
    assert not robbery.start_vault(w, a)          # yanlış mekanın anahtarı
    a.inv.keys.append(Key(RARE, "Otel"))
    assert robbery.start_vault(w, a)
    assert a.inv.has_key(RARE, "Otel") is None
    t = run_until_done(w, a)
    assert t == pytest.approx(20.0, abs=0.06)
    assert a.inv.cash == 30000 and a.inv.goods == 0
    assert a.inv.combo == 0                       # kasa kombo saymaz
    assert a.inv.has_key(RARE, "Eczane")


def test_legendary_robbery_alarm_and_payout(w):
    a = thief(w)
    place(w, a, "Merkez bankası")
    assert not robbery.can_rob(w, a, "Merkez bankası")[0]
    a.inv.keys.append(Key(LEGENDARY))
    assert robbery.start_robbery(w, a)
    assert a.inv.has_key(LEGENDARY) is None
    assert "Merkez bankası" in w.alarms
    assert any(e.kind == "alarm" and e.broadcast for e in w.events)
    t = run_until_done(w, a)
    assert t == pytest.approx(70.0, abs=0.06)
    assert a.inv.cash == 120000
    assert "Merkez bankası" not in w.alarms
    assert a.inv.legendary_robberies == 1


def test_abort_keeps_partial_loot_and_cooldown(w):
    a = thief(w)
    place(w, a, "Villa 1")
    robbery.start_robbery(w, a)
    for _ in range(int(12.5 / w.cfg["tick_dt"])):
        w.tick()
    robbery.abort_activity(w, a, "polis")
    assert a.state == IDLE and a.activity is None
    assert a.inv.goods == pytest.approx(12000 * 12.5 / 25, rel=0.01)
    assert a.inv.combo == 0                        # yarım soygun kombo saymaz (config)
    assert not robbery.can_rob(w, a, "Villa 1")[0]
    assert w.venue_states["Villa 1"].robber is None


def test_exit_banks_cash_and_respawns_as_civilian(w):
    a = thief(w)
    a.inv.cash, a.inv.goods = 50000, 3000
    a.civilian = False
    a.node = w.exit_nodes[0]
    a.edge = None
    assert robbery.exit_map(w, a)
    assert a.state == OUT and not a.visible
    assert a.inv.banked == 50000 and a.inv.total_banked == 50000 and a.inv.cash == 0
    assert a.inv.goods == 3000                     # satılmamış eşya kalır (config)
    t = 0.0
    while a.state == OUT:
        w.tick()
        t += w.cfg["tick_dt"]
    assert 3.0 - 0.06 <= t <= 4.0 + 0.06
    assert a.civilian and a.visible
    assert w.graph.nodes[a.node].kind == "kavsak"


def test_heat_rule_off_by_default_and_works_when_on():
    w = make_world()
    assert w.rules.heat_factor(w.venue_states["Kafe"], 0.0) == 1.0
    rules = load_config("rules")
    rules["heat_rule"]["enabled"] = True
    w2 = World(seed=1, rules_cfg=rules, controllers={THIEF: Idle(), POLICE: Idle()})
    st = w2.venue_states["Kafe"]
    st.recent = [0.0, 10.0]
    assert w2.rules.heat_factor(st, 20.0) == pytest.approx(0.64)
    assert w2.rules.heat_factor(st, 500.0) == 1.0  # pencere dışına çıktı


def test_full_game_money_is_conserved():
    """Uzun maç: para yoktan var olmuyor, kaybolmuyor, kurallar kilitlenmiyor."""
    for ctrl in ("ai", "test"):
        cfg = load_config("sim")
        cfg["agents"]["thief_controller"] = ctrl
        w = World(cfg=cfg, seed=5)
        w.run(900)
        c = w.event_counts
        assert c["rob_done"] > 30 and c["sell"] > 5 and c["exit"] > 5, (ctrl, dict(c))
        for a in w.thieves():
            i = a.inv
            # henüz harcama yok: güvene alınan + taşınan nakit = nakit girişi - kaybedilen nakit
            assert i.total_banked + i.cash == pytest.approx(i.cash_income - i.cash_lost, abs=1e-6),                 (ctrl, a.name)
            assert i.goods == pytest.approx(i.goods_income - i.goods_sold - i.goods_lost, abs=1e-6)
            assert i.goods >= 0 and i.cash >= 0
        # Hiçbir mekan iki kişi tarafından aynı anda soyulmuyor
        robbing = [a.activity.venue for a in w.agents if a.activity and a.activity.kind == "rob"]
        assert len(robbing) == len(set(robbing))


def test_deterministic_with_rules():
    a, b = World(seed=9), World(seed=9)
    a.run(300)
    b.run(300)
    assert [t.inv.total_banked for t in a.thieves()] == [t.inv.total_banked for t in b.thieves()]
    assert [e.text for e in a.events] == [e.text for e in b.events]
