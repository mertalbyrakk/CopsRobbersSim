"""Evrim motoru testleri: sınırlar, adil eşleşme, seçilim, determinizm."""
import json
from collections import Counter

import pytest

from sim.balance import load_world_configs
from sim.config import load_config
from sim.evolve import Evolution, Individual, Runner, handmade

CFGS = load_world_configs(True)
FIXED = handmade(CFGS["personalities"], CFGS["ai_thief"], ("Güvenli", "Agresif", "Pusucu"))


def cfg(**kw):
    c = load_config("evolve")
    c.update(population=10, generations=8, matches_per_generation=10, elites=3, immigrants=1,
             final_matches=10, seconds=60)
    c.update(kw)
    return c


class FakeRunner:
    """Maç yerine: para = 100 bin * sabır - 50 bin * açgözlülük (bilinen en iyi: sabır 1, aç. 0)."""
    def run(self, jobs):
        keys = ("aborted", "switches", "robberies", "deaths", "arrested")
        return [[{"banked": 1e5 * g["patience"] - 5e4 * g["greed"], **dict.fromkeys(keys, 0)}
                 for g in slots] for slots, _, _ in jobs]


def in_bounds(evo):
    return all(lo <= i.genes[k] <= hi for i in evo.population for k, (lo, hi) in evo.bounds.items())


def test_handmade_uses_shared_habits():
    assert FIXED[0]["commitment"] == CFGS["ai_thief"]["switch_margin"]
    assert set(FIXED[0]) == set(Evolution(cfg(), FIXED).bounds)


def test_everyone_plays_equally_and_seeds_are_unique():
    evo = Evolution(cfg(), FIXED)
    jobs, seats = evo._jobs(evo.population, 20)
    counts = Counter(i for who in seats for i in who if i is not None)
    assert len(counts) == 10 and max(counts.values()) - min(counts.values()) <= 1
    assert all(who.count(None) == 2 and len(who) == 8 for who in seats)
    assert len({s for _, s, _ in jobs}) == 20 and min(s for _, s, _ in jobs) >= 1_000_000


def test_evolution_finds_known_optimum():
    evo = Evolution(cfg(population=40, generations=15, elites=6, matches_per_generation=60), FIXED)
    for _ in range(15):
        evo.step(FakeRunner())
        assert len(evo.population) == 40 and in_bounds(evo)
    best = evo.finish(FakeRunner())[0].genes
    assert best["patience"] > 0.9 and best["greed"] < 0.1


def test_elites_survive_and_old_scores_fade():
    evo = Evolution(cfg(), FIXED)
    evo.evaluate(evo.population, 10, FakeRunner())
    top = evo.population[:3]
    evo.breed()
    assert evo.population[:3] == top and evo.generation == 1
    a = Individual(dict(FIXED[0]), score=1e9, n=10)
    evo.evaluate([a], 1, FakeRunner())
    assert a.score < 1e9 and a.n > 5


def test_real_matches_same_result_for_any_worker_count():
    def run(workers):
        evo = Evolution(cfg(generations=2, matches_per_generation=4), FIXED)
        with Runner(CFGS, workers) as r:
            return [evo.step(r), evo.step(r)], [(i.score, i.genes) for i in evo.population]
    assert run(1) == run(3)


def test_bad_config_is_rejected():
    with pytest.raises(ValueError):
        Evolution(cfg(elites=9, immigrants=1), FIXED)
    c = cfg()
    c["genes"]["yok"] = [0, 1]
    with pytest.raises(ValueError):
        Evolution(c, FIXED)


def test_watch_roster_argument():
    from main_watch import parse_roster
    types = CFGS["personalities"]["thief_types"]
    assert parse_roster(["Evrimleşmiş=4", "Pusucu=2"], types) == {"Evrimleşmiş": 4, "Pusucu": 2}
    for bad in ("Yok=2", "Pusucu", "Pusucu=0", "Pusucu=x"):
        with pytest.raises(ValueError):
            parse_roster([bad], types)


def test_command_line_saves_history(tmp_path, capsys):
    import main_evolve
    main_evolve.main(["--generations", "2", "--matches", "2", "--final-matches", "2", "--seconds", "30",
                      "--workers", "1", "--out", str(tmp_path)])
    d = json.loads((tmp_path / "evrim.json").read_text(encoding="utf-8"))
    assert len(d["gecmis"]) == 2 and d["kazananlar"] and "Final" in capsys.readouterr().out
