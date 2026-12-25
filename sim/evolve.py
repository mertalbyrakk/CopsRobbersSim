"""İki taraflı evrim: hırsız ve polis değerlerini maç sonuçlarından öğrenir (pygame yok).

Birey = config/evolve.json'daki genlerin bir değer takımı. Hırsız bireyi bir hırsızdır; polis
bireyi bütün takımdır. Kurallar ve karar formülleri değişmez; evrim sadece hangi değerlerin
daha çok kazandırdığını arar. Aynı tohum (seed) ve ayarlar aynı sonucu verir; işçi sayısı
sonucu değiştirmez.
"""
from __future__ import annotations

import copy
import multiprocessing as mp
import random
import statistics
from dataclasses import dataclass

from . import balance
from .agent import POLICE, THIEF
from .balance import Roster, auto_workers, play
from .personality import HABITS, POLICE_HABITS, POLICE_TRAITS, TRAITS

GENES = {THIEF: TRAITS + HABITS, POLICE: POLICE_TRAITS + POLICE_HABITS}


@dataclass
class Individual:
    genes: dict[str, float]
    score: float = 0.0          # rakiplerinin ortalamasına göre fark ($)
    n: float = 0.0              # puanın dayandığı (ağırlıklı) maç sayısı
    born: int = 0


def gene_bounds(side_cfg: dict, team: str) -> dict[str, tuple[float, float]]:
    genes = {k: tuple(v) for k, v in side_cfg["genes"].items() if not k.startswith("_")}
    wrong = set(genes) ^ set(GENES[team])
    if wrong:
        raise ValueError(f"evolve.json: {team} genleri uyuşmuyor: {', '.join(sorted(wrong))}")
    return genes


def handmade_thieves(pers_cfg: dict, thief_cfg: dict, names=None) -> list[dict[str, float]]:
    """Eldeki hırsız kişilikleri, davranış değerleri ortak ayardan doldurulmuş olarak."""
    shared = {"commitment": thief_cfg["switch_margin"],
              "flee_threshold": thief_cfg["abort"]["threshold"],
              "min_win": thief_cfg["attack"]["min_win"],
              "fear_floor": thief_cfg["value"]["fear_floor"],
              "power_trust": thief_cfg["value"]["power_trust"]}
    return _filled(pers_cfg["thief_types"], names, shared, TRAITS)


def handmade_police(pers_cfg: dict, police_cfg: dict, names=None) -> list[dict[str, float]]:
    shared = {"commitment": police_cfg["switch_margin"], "patrol_rate": police_cfg["patrol"]["rate"],
              "crowd_penalty": police_cfg["chase"]["crowd_penalty"]}
    return _filled(pers_cfg["police_types"], names, shared, POLICE_TRAITS)


def _filled(types: dict, names, shared: dict, traits) -> list[dict[str, float]]:
    out = []
    for n in names or types:
        v = types[n]
        out.append({**{k: float(v[k]) for k in traits},
                    **{k: float(v[k]) if v.get(k) is not None else float(d) for k, d in shared.items()}})
    return out


# --- maç ----------------------------------------------------------------
def _match(job: tuple, cfgs: dict | None = None) -> list[dict]:
    """job = (hırsız genleri [sıra = başlangıç yeri], polis genleri ya da None, seed, saniye).
    None: eldeki polis kadrosu oynar. Karakter başına ölçümler, önce hırsızlar."""
    slots, police, seed, seconds = job
    cfgs = dict(cfgs or balance._shared["cfgs"])
    pers = cfgs["personalities"] = copy.deepcopy(cfgs["personalities"])
    pers["thief_types"] = {f"h{i}": g for i, g in enumerate(slots)}
    team = pers["police_roster"]
    if police is not None:
        pers["police_types"] = {"p": police}
        team = {"p": sum(team.values())}
    roster = Roster.make({t: 1 for t in pers["thief_types"]}, team, pers)
    try:
        rows = play(roster, seed, [seconds], cfgs)
    except Exception as e:
        raise RuntimeError(f"evrim maçı çöktü: seed {seed}: {e!r}") from e
    return sorted(rows, key=lambda r: r["team"] != THIEF)       # sıralama kararlı


class Runner:
    """Nesiller boyunca açık kalan işçi havuzu."""

    def __init__(self, cfgs: dict, workers: int = 0):
        self.cfgs, self.pool = cfgs, None
        workers = workers or auto_workers()
        if workers > 1:
            self.pool = mp.get_context("spawn").Pool(workers, balance._init_worker, (cfgs, []))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.pool:
            self.pool.terminate()
            self.pool.join()

    def run(self, jobs: list) -> list[list[dict]]:
        if self.pool:
            return self.pool.map(_match, jobs, chunksize=1)
        return [_match(j, self.cfgs) for j in jobs]


# --- bir tarafın bireyleri ------------------------------------------------
class Population:
    def __init__(self, team: str, cfg: dict, fixed: list[dict], rng: random.Random):
        c = cfg[team]
        self.cfg, self.side, self.rng, self.fixed = cfg, c, rng, fixed
        self.bounds = gene_bounds(c, team)
        if c["elites"] + c["immigrants"] >= c["population"]:
            raise ValueError(f"evolve.json: {team}: elites + immigrants, population'dan küçük olmalı")
        # başlangıç: eldeki kişilikler, onların değişmiş halleri ve üçte bir tamamen rastgele
        self.members = [Individual(dict(g)) for g in fixed][:c["population"]]
        while len(self.members) < c["population"]:
            g = (self.random_genes() if len(self.members) % 3 == 0
                 else self.mutate(rng.choice(fixed), 0, rate=1.0))
            self.members.append(Individual(g))

    @property
    def elite(self) -> list[Individual]:
        return self.members[:self.side["elites"]]           # puana göre sıralıyken

    def center(self) -> dict[str, float]:
        return {k: statistics.fmean(e.genes[k] for e in self.elite) for k in self.bounds}

    def random_genes(self) -> dict[str, float]:
        return {k: self.rng.uniform(lo, hi) for k, (lo, hi) in self.bounds.items()}

    def mutate(self, genes: dict, generation: int, rate: float | None = None) -> dict[str, float]:
        c, out = self.cfg, dict(genes)
        first, last = c["mutation_sigma"]
        sigma = first + (last - first) * min(1.0, generation / max(1, c["generations"] - 1))
        for k, (lo, hi) in self.bounds.items():
            if self.rng.random() < (c["mutation_rate"] if rate is None else rate):
                out[k] = min(hi, max(lo, out[k] + self.rng.gauss(0, sigma * (hi - lo))))
        return out

    def breed(self, generation: int) -> None:
        c, pop, rng = self.side, self.members, self.rng

        def parent() -> Individual:
            return max(rng.sample(pop, min(self.cfg["tournament"], len(pop))), key=lambda x: x.score)
        new = list(self.elite)
        while len(new) < c["population"] - c["immigrants"]:
            a, b = parent().genes, parent().genes
            child = {k: rng.choice((a[k], b[k])) for k in self.bounds}
            new.append(Individual(self.mutate(child, generation), born=generation))
        while len(new) < c["population"]:
            new.append(Individual(self.random_genes(), born=generation))
        self.members = new

    def finalists(self) -> list[Individual]:
        """En iyiler ve ortalamaları, puanları sıfırlanmış olarak."""
        return [Individual(dict(e.genes), born=e.born) for e in self.elite] + [Individual(self.center())]


# --- evrim --------------------------------------------------------------
class Evolution:
    def __init__(self, cfg: dict, fixed_thieves: list[dict], fixed_police: list[dict],
                 team_size: int = 8):
        self.cfg, self.team_size = cfg, team_size
        self.rng = random.Random(cfg["seed"])
        self.next_seed = 1_000_000 * (cfg["seed"] + 1)       # denge testinin seed'leriyle çakışmaz
        self.generation, self.history = 0, []
        self.thieves = Population(THIEF, cfg, fixed_thieves, self.rng)
        self.police = Population(POLICE, cfg, fixed_police, self.rng) if cfg["learn_police"] else None

    def _deal(self, size: int):
        """Herkesin (en fazla 1 farkla) aynı sayıda oynaması için karıştırılmış deste."""
        while True:
            deck = list(range(size))
            self.rng.shuffle(deck)
            yield from deck

    def _jobs(self, thieves: list[Individual], police: list[Individual], matches: int):
        """Maçlar ve oturma düzeni: (hırsız sıraları, polis sırası); None = eldeki kişilik."""
        c = self.cfg
        old = c["handmade_per_match"]
        t_deck, p_deck = self._deal(len(thieves)), self._deal(len(police))
        jobs, seats = [], []
        for m in range(matches):
            who = [next(t_deck) for _ in range(self.team_size - old)] + [None] * old
            self.rng.shuffle(who)
            every = c["handmade_police_every"]
            cop = None if not police or (every and m % every == every - 1) else next(p_deck)
            slots = [dict(self.rng.choice(self.thieves.fixed)) if i is None else thieves[i].genes
                     for i in who]
            jobs.append((slots, None if cop is None else police[cop].genes, self.next_seed, c["seconds"]))
            seats.append((who, cop))
            self.next_seed += 1
        return jobs, seats

    def _score(self, group: list[Individual], got: list[list[float]]) -> None:
        for ind, xs in zip(group, got):
            if xs:
                old = ind.n * self.cfg["old_score_weight"]       # eski puan eski rakiplere karşıydı
                ind.score = (ind.score * old + sum(xs)) / (old + len(xs))
                ind.n = old + len(xs)
        group.sort(key=lambda x: -x.score)

    def evaluate(self, thieves: list[Individual], police: list[Individual], matches: int,
                 runner: Runner) -> dict:
        """İki tarafı oynatır, puanlarını günceller; bu turun özet ölçümlerini döner."""
        jobs, seats = self._jobs(thieves, police, matches)
        t_got: list[list[float]] = [[] for _ in thieves]
        p_got: list[list[float]] = [[] for _ in police]
        rows = {"evolved": [], "handmade": []}
        income = {"evolved": [], "handmade": []}
        for out, (who, cop) in zip(runner.run(jobs), seats):
            ts, ps = out[:len(who)], out[len(who):]
            mean = statistics.fmean(r["banked"] for r in ts)
            for r, i in zip(ts, who):
                rows["handmade" if i is None else "evolved"].append(r)
                if i is not None:
                    t_got[i].append(r["banked"] - mean)
            team = sum(r["income"] for r in ps)
            income["handmade" if cop is None else "evolved"].append(team)
            if cop is not None:
                p_got[cop].append(team)
        self._score(thieves, t_got)
        if income["evolved"]:
            mean = statistics.fmean(income["evolved"])
            self._score(police, [[x - mean for x in xs] for xs in p_got])
        info = {f"{side}_{k}": statistics.fmean(r[k] for r in rs) if rs else None
                for side, rs in rows.items()
                for k in ("banked", "aborted", "switches", "robberies", "deaths", "arrested")}
        info.update({f"{side}_police": statistics.fmean(x) if x else None for side, x in income.items()})
        return info

    def step(self, runner: Runner) -> dict:
        """Bir nesil: oynat, kaydet, (son nesil değilse) iki tarafı da yenile."""
        cops = self.police.members if self.police else []
        info = self.evaluate(self.thieves.members, cops, self.cfg["matches_per_generation"], runner)
        info.update(generation=self.generation, thief_genes=self.thieves.center(),
                    police_genes=self.police.center() if self.police else None)
        self.history.append(info)
        if self.generation < self.cfg["generations"] - 1:
            self.generation += 1
            self.thieves.breed(self.generation)
            if self.police:
                self.police.breed(self.generation)
        return info

    def finish(self, runner: Runner) -> tuple[list[Individual], list[Individual]]:
        """Son nesillerin en iyileri yeni maçlarda birbirine karşı baştan puanlanır: şanslı olan
        değil, iyi olan seçilsin. (hırsızlar, polisler) sıralı döner, ilkler kazanan."""
        thieves = self.thieves.finalists()
        police = self.police.finalists() if self.police else []
        self.evaluate(thieves, police, self.cfg["final_matches"], runner)
        return thieves, police
