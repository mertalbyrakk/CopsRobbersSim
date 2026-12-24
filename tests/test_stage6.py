"""6. aşama testleri: alışveriş, level, ekipman sınırları, polisin level atlaması."""
import pytest

from sim import robbery
from sim.agent import OUT, POLICE, THIEF
from sim.combat import arrest
from sim.config import load_config
from sim.controllers import Controller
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
def w():
    return World(seed=1, controllers={THIEF: Idle(), POLICE: Idle()})


def at_exit_with(w, a, cash):
    a.place_at(w.graph, w.exit_nodes[0])
    a.inv.cash = a.inv.cash_income = cash
    assert robbery.exit_map(w, a)
    return a


def test_everyone_starts_level_1_with_basic_gear(w):
    for a in w.thieves():
        assert (a.level, a.weapon_level, a.armor_level, a.car_level) == (1, 1, 0, 1)


def test_shopping_happens_on_exit_and_spends_banked_only(w):
    a = w.thieves()[0]
    a.personality = pers("Agresif")
    at_exit_with(w, a, 130000)
    assert a.state == OUT
    assert a.level == 2
    assert a.inv.total_banked == 130000                     # harcanan da kazanca dahil
    assert a.inv.banked == pytest.approx(130000 - a.inv.spent)
    assert a.inv.spent >= 100000
    assert any(e.kind == "shop" for e in w.events)


def test_cannot_buy_gear_above_own_level(w):
    a = w.thieves()[0]
    a.personality = pers("Agresif")
    a.inv.banked = 90000                                    # level parası yok
    opts = w.economy.options(w, a)
    assert opts == []                                       # level 1'de satın alınabilir ekipman yok
    a.level = 2
    kinds = {(o.kind, o.level) for o in w.economy.options(w, a)}
    assert ("weapon", 2) in kinds and ("weapon", 3) not in kinds


def test_looted_gear_above_level_is_kept(w):
    a = w.thieves()[0]
    a.weapon_level = 3                                      # öldürdüğünden aldı
    a.personality = pers("Agresif")
    at_exit_with(w, a, 26000)
    assert a.weapon_level == 3 and a.level == 1


def test_max_level_is_3(w):
    a = w.thieves()[0]
    a.personality = pers("Agresif")
    at_exit_with(w, a, 2_000_000)
    assert a.level == 3
    assert (a.weapon_level, a.armor_level, a.car_level) == (3, 3, 3)
    assert not w.economy.options(w, a)
    assert w.records["first_max_level"][0] == a.name


def test_bought_car_makes_faster_and_gear_makes_stronger(w):
    a = w.thieves()[0]
    a.personality = pers("Güvenli")
    speed, power = a.speed, w.combat.power(a)
    at_exit_with(w, a, 400000)
    assert a.speed > speed * 1.1 and w.combat.power(a) > power


def test_personality_changes_what_is_bought_first():
    first = {}
    for name in ("Agresif", "Güvenli"):
        w = World(seed=1, controllers={THIEF: Idle(), POLICE: Idle()})
        a = w.thieves()[0]
        a.personality = pers(name)
        a.level = 2
        a.inv.banked = 40000                                # hepsine yetmez
        first[name] = w.economy.options(w, a)[0].kind
    assert first["Agresif"] in ("weapon", "armor")
    assert first["Güvenli"] == "car"                        # korkak: önce kaçabilmek


def test_patient_thief_saves_for_level(w):
    a = w.thieves()[0]
    a.personality = pers("Pusucu")                          # sabır 0.9
    a.level = 2
    at_exit_with(w, a, 120000)                              # level 3 için 250k gerekir; 120k >= %40
    assert a.inv.spent == 0 and a.inv.banked == 120000
    b = w.thieves()[1]
    b.personality = pers("Agresif")                         # sabır 0.2: harcar
    b.level = 2
    at_exit_with(w, b, 120000)
    assert b.inv.spent > 0


def test_police_level_up_from_arrest_income(w):
    cop = next(x for x in w.agents if x.team == POLICE)
    t = w.thieves()[0]
    t.civilian = False
    t.inv.cash = t.inv.cash_income = 260000
    speed = cop.speed
    arrest(w, t, cop)                                       # 130k kazanç -> level 2
    assert cop.level == 2 and cop.weapon_level == cop.armor_level == cop.car_level == 2
    assert w.combat.power(cop) == 22 and cop.speed > speed
    t2 = w.thieves()[1]
    t2.civilian = False
    t2.inv.cash = t2.inv.cash_income = 300000
    arrest(w, t2, cop)                                      # 280k toplam -> level 3
    assert cop.level == 3 and w.combat.power(cop) == 32


def test_long_game_economy_is_consistent():
    w = World(seed=3)
    w.run(1800)
    assert w.event_counts["shop"] > 0
    for a in w.thieves():
        i = a.inv
        assert i.banked == pytest.approx(i.total_banked - i.spent, abs=1e-6)
        assert i.banked >= -1e-6
        assert a.weapon_level <= 3 and a.level <= 3
        assert sum(p[3] for p in i.purchases) == pytest.approx(i.spent)
