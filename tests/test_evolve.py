"""Evrim motoru testleri: sınırlar, adil eşleşme, seçilim, determinizm."""
import copy
import json
from collections import Counter

import pytest

from sim.balance import load_world_configs
from sim.config import load_config
from sim.world import World
from sim.evolve import Evolution, Individual, Runner, _match, handmade_police, handmade_thieves

CFGS = load_world_configs(True)
THIEVES = handmade_thieves(CFGS["personalities"], CFGS["ai_thief"])
POLICE = handmade_police(CFGS["personalities"], CFGS["ai_police"])


def cfg(**kw):
    c = copy.deepcopy(load_config("evolve"))
    c.update(generations=8, matches_per_generation=14, final_matches=14, seconds=60)
    c["thief"].update(population=10, elites=3, immigrants=1)
    c["police"].update(population=6, elites=2, immigrants=1)
    c.update(kw)
    return c


def evolution(**kw):
    return Evolution(cfg(**kw), THIEVES, POLICE)


class FakeRunner:
    """Maç yerine bilinen en iyi: hırsızda sabır 1 + açgözlülük 0, poliste kovalama 1."""
    def run(self, jobs):
        zero = dict.fromkeys(("aborted", "switches", "robberies", "deaths", "arrested"), 0)
        return [[{"banked": 1e5 * g["patience"] - 5e4 * g["greed"], **zero} for g in slots]
                + [{"income": 1e4 * (p["chase"] if p else 0.5)}] * 5 for slots, p, _, _ in jobs]


def in_bounds(pop):
    return all(lo <= i.genes[k] <= hi for i in pop.members for k, (lo, hi) in pop.bounds.items())


def test_handmade_uses_shared_habits():
    assert THIEVES[0]["commitment"] == CFGS["ai_thief"]["switch_margin"]
    assert POLICE[0]["patrol_rate"] == CFGS["ai_police"]["patrol"]["rate"]
    evo = evolution()
    assert set(THIEVES[0]) == set(evo.thieves.bounds) and set(POLICE[0]) == set(evo.police.bounds)


def test_everyone_plays_equally_and_seeds_are_unique():
    evo = evolution()
    jobs, seats = evo._jobs(evo.thieves.members, evo.police.members, 21)
    counts = Counter(i for who, _ in seats for i in who if i is not None)
    assert len(counts) == 10 and max(counts.values()) - min(counts.values()) <= 1
    assert all(who.count(None) == 2 and len(who) == 8 for who, _ in seats)
    cops = Counter(c for _, c in seats)
    assert cops.pop(None) == 3 and set(cops.values()) == {3} and len(cops) == 6
    assert len({j[2] for j in jobs}) == 21 and min(j[2] for j in jobs) >= 1_000_000


def test_evolution_finds_known_optimum_on_both_sides():
    evo = evolution(generations=15, matches_per_generation=60)
    evo.cfg["thief"].update(population=40, elites=6)
    evo = Evolution(evo.cfg, THIEVES, POLICE)
    for _ in range(15):
        evo.step(FakeRunner())
        assert in_bounds(evo.thieves) and in_bounds(evo.police)
        assert len(evo.thieves.members) == 40 and len(evo.police.members) == 6
    thieves, police = evo.finish(FakeRunner())
    assert thieves[0].genes["patience"] > 0.9 and thieves[0].genes["greed"] < 0.1
    assert police[0].genes["chase"] > 0.9


def test_elites_survive_and_old_scores_fade():
    evo = evolution()
    evo.evaluate(evo.thieves.members, evo.police.members, 14, FakeRunner())
    top, cops = evo.thieves.elite, evo.police.elite
    evo.thieves.breed(1)
    evo.police.breed(1)
    assert evo.thieves.members[:3] == top and evo.police.members[:2] == cops
    a = Individual(dict(THIEVES[0]), score=1e9, n=10)
    evo.evaluate([a], [], 1, FakeRunner())
    assert a.score < 1e9 and a.n > 5


def test_police_genes_change_the_match():
    slots = THIEVES[:1] * 8
    lazy = {**POLICE[0], "chase": 0.0, "hold_exit": 1.0, "patrol_rate": 20.0, "crowd_penalty": 3.0}
    a, b = (_match((slots, p, 5, 400), CFGS) for p in (POLICE[0], lazy))
    assert [r["team"] for r in a] == ["thief"] * 8 + ["police"] * 5
    assert a != b


def test_real_matches_same_result_for_any_worker_count():
    def run(workers):
        evo = evolution(generations=2, matches_per_generation=4)
        with Runner(CFGS, workers) as r:
            return ([evo.step(r), evo.step(r)],
                    [(i.score, i.genes) for p in (evo.thieves, evo.police) for i in p.members])
    assert run(1) == run(3)


def test_bad_config_is_rejected():
    c = cfg()
    c["police"].update(elites=5, immigrants=1)
    with pytest.raises(ValueError):
        Evolution(c, THIEVES, POLICE)
    c = cfg()
    c["thief"]["genes"]["yok"] = [0, 1]
    with pytest.raises(ValueError):
        Evolution(c, THIEVES, POLICE)


def test_evolved_police_team_plays():
    w = World(seed=4, personalities_cfg={**CFGS["personalities"], "police_roster": {"Evrim polisi": 5}})
    cops = [a for a in w.agents if a.team == "police"]
    assert len(cops) == 5 and all(a.personality.crowd_penalty > 2 for a in cops)
    w.run(300)
    assert sum(a.inv.arrests for a in cops) > 0


def test_watch_roster_argument():
    from main_watch import parse_roster
    types = CFGS["personalities"]["thief_types"]
    assert parse_roster(["Evrimleşmiş=4", "Pusucu=2"], types) == {"Evrimleşmiş": 4, "Pusucu": 2}
    for bad in ("Yok=2", "Pusucu", "Pusucu=0", "Pusucu=x"):
        with pytest.raises(ValueError):
            parse_roster([bad], types)


@pytest.mark.parametrize("extra", [[], ["--fixed-police"]])
def test_command_line_saves_history(tmp_path, capsys, extra):
    import main_evolve
    main_evolve.main(["--generations", "2", "--matches", "2", "--final-matches", "2", "--seconds", "30",
                      "--workers", "1", "--out", str(tmp_path), *extra])
    d = json.loads((tmp_path / "evrim.json").read_text(encoding="utf-8"))
    assert len(d["gecmis"]) == 2 and d["hirsizlar"] and bool(d["polisler"]) != bool(extra)
    assert "Final" in capsys.readouterr().out
