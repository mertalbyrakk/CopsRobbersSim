"""Hırsız evrimi: kişilik ve davranış değerlerini maç sonuçlarından öğrenir (pygame yok).

Birey = config/evolve.json'daki genlerin bir değer takımı. Kurallar ve karar formülleri
değişmez; evrim sadece hangi değerlerin daha çok para güvene aldırdığını arar. Aynı tohum
(seed) ve ayarlar aynı sonucu verir; işçi sayısı sonucu değiştirmez.
"""
from __future__ import annotations

import copy
import multiprocessing as mp
import random
import statistics
from dataclasses import dataclass, field

from . import balance
from .balance import Roster, auto_workers, play
from .personality import HABITS, TRAITS


@dataclass
class Individual:
    genes: dict[str, float]
    score: float = 0.0          # maç ortalamasına göre fark ($)
    n: float = 0.0              # puanın dayandığı (ağırlıklı) maç sayısı
    born: int = 0


def gene_bounds(cfg: dict) -> dict[str, tuple[float, float]]:
    genes = {k: tuple(v) for k, v in cfg["genes"].items() if not k.startswith("_")}
    unknown = set(genes) - set(TRAITS + HABITS)
    if unknown:
        raise ValueError(f"evolve.json: bilinmeyen gen: {', '.join(sorted(unknown))}")
    return genes


def handmade(pers_cfg: dict, thief_cfg: dict, names) -> list[dict[str, float]]:
    """Eldeki kişilikler, davranış değerleri ortak ayardan doldurulmuş olarak."""
    shared = {"commitment": thief_cfg["switch_margin"], "flee_threshold": thief_cfg["abort"]["threshold"],
              "min_win": thief_cfg["attack"]["min_win"], "fear_floor": thief_cfg["value"]["fear_floor"],
              "power_trust": thief_cfg["value"]["power_trust"]}
    out = []
    for n in names:
        v = pers_cfg["thief_types"][n]
        out.append({**{k: float(v[k]) for k in TRAITS},
                    **{k: float(v[k]) if v.get(k) is not None else shared[k] for k in HABITS}})
    return out


# --- maç ----------------------------------------------------------------
def _match(job: tuple[list[dict], int, int], cfgs: dict | None = None) -> list[dict]:
    """8 hırsızı (gen takımları, sıra = başlangıç yeri) oynatır; hırsız başına ölçümler."""
    slots, seed, seconds = job
    cfgs = dict(cfgs or balance._shared["cfgs"])
    pers = cfgs["personalities"] = copy.deepcopy(cfgs["personalities"])
    pers["thief_types"] = {f"h{i}": g for i, g in enumerate(slots)}
    roster = Roster.make({t: 1 for t in pers["thief_types"]}, pers["police_roster"], pers)
    try:
        return play(roster, seed, [seconds], cfgs)[:len(slots)]
    except Exception as e:
        raise RuntimeError(f"evrim maçı çöktü: seed {seed}: {e!r}") from e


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


# --- evrim --------------------------------------------------------------
@dataclass
class Evolution:
    cfg: dict
    fixed: list[dict]                   # eldeki kişilikler
    team_size: int = 8
    generation: int = 0
    population: list[Individual] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)

    def __post_init__(self):
        c = self.cfg
        self.bounds = gene_bounds(c)
        self.rng = random.Random(c["seed"])
        self.next_seed = 1_000_000 * (c["seed"] + 1)     # denge testinin seed'leriyle çakışmaz
        if c["elites"] + c["immigrants"] >= c["population"]:
            raise ValueError("evolve.json: elites + immigrants, population'dan küçük olmalı")
        # başlangıç: eldeki kişilikler, onların değişmiş halleri ve üçte bir tamamen rastgele
        self.population = [Individual(dict(g)) for g in self.fixed][:c["population"]]
        while len(self.population) < c["population"]:
            if len(self.population) % 3 == 0:
                g = self.random_genes()
            else:
                g = self.mutate(self.rng.choice(self.fixed), 1.0)
            self.population.append(Individual(g))

    def random_genes(self) -> dict[str, float]:
        return {k: self.rng.uniform(lo, hi) for k, (lo, hi) in self.bounds.items()}

    def mutate(self, genes: dict, rate: float | None = None) -> dict[str, float]:
        c, out = self.cfg, dict(genes)
        first, last = c["mutation_sigma"]
        sigma = first + (last - first) * min(1.0, self.generation / max(1, c["generations"] - 1))
        for k, (lo, hi) in self.bounds.items():
            if self.rng.random() < (c["mutation_rate"] if rate is None else rate):
                out[k] = min(hi, max(lo, out[k] + self.rng.gauss(0, sigma * (hi - lo))))
        return out

    def _jobs(self, group: list[Individual], matches: int) -> tuple[list, list]:
        """Her birey (en fazla 1 farkla) aynı sayıda maça girer; yerler karıştırılır."""
        per = self.team_size - self.cfg["handmade_per_match"]
        deck: list[int] = []
        jobs, seats = [], []
        for _ in range(matches):
            picked: list[int] = []
            while len(picked) < per:
                if not deck:
                    deck = list(range(len(group)))
                    self.rng.shuffle(deck)
                picked.append(deck.pop())
            who = picked + [None] * self.cfg["handmade_per_match"]
            self.rng.shuffle(who)
            slots = [dict(self.rng.choice(self.fixed)) if i is None else group[i].genes for i in who]
            jobs.append((slots, self.next_seed, self.cfg["seconds"]))
            seats.append(who)
            self.next_seed += 1
        return jobs, seats

    def evaluate(self, group: list[Individual], matches: int, runner: Runner) -> dict:
        """Bireyleri oynatır, puanlarını günceller; bu turun özet ölçümlerini döner."""
        jobs, seats = self._jobs(group, matches)
        got: list[list[float]] = [[] for _ in group]
        evolved, fixed = [], []
        for rows, who in zip(runner.run(jobs), seats):
            mean = statistics.fmean(r["banked"] for r in rows)
            for r, i in zip(rows, who):
                (fixed if i is None else evolved).append(r)
                if i is not None:
                    got[i].append(r["banked"] - mean)
        for ind, xs in zip(group, got):
            if xs:
                old = ind.n * self.cfg["old_score_weight"]       # eski puan eski rakiplere karşıydı
                ind.score = (ind.score * old + sum(xs)) / (old + len(xs))
                ind.n = old + len(xs)
        group.sort(key=lambda x: -x.score)

        def avg(rs, k):
            return statistics.fmean(r[k] for r in rs) if rs else None
        return {f"{side}_{k}": avg(rs, k) for side, rs in (("evolved", evolved), ("handmade", fixed))
                for k in ("banked", "aborted", "switches", "robberies", "deaths", "arrested")}

    def breed(self) -> None:
        c, pop, rng = self.cfg, self.population, self.rng       # puana göre sıralı
        self.generation += 1

        def parent() -> Individual:
            return max(rng.sample(pop, min(c["tournament"], len(pop))), key=lambda x: x.score)
        new = pop[:c["elites"]]
        while len(new) < c["population"] - c["immigrants"]:
            a, b = parent().genes, parent().genes
            child = {k: rng.choice((a[k], b[k])) for k in self.bounds}
            new.append(Individual(self.mutate(child), born=self.generation))
        while len(new) < c["population"]:
            new.append(Individual(self.random_genes(), born=self.generation))
        self.population = new

    def step(self, runner: Runner) -> dict:
        """Bir nesil: oynat, kaydet, (son nesil değilse) yenile."""
        info = self.evaluate(self.population, self.cfg["matches_per_generation"], runner)
        elite = self.population[:self.cfg["elites"]]
        info.update(generation=self.generation, best_score=elite[0].score,
                    elite_genes={k: statistics.fmean(e.genes[k] for e in elite) for k in self.bounds})
        self.history.append(info)
        if self.generation < self.cfg["generations"] - 1:
            self.breed()
        return info

    def finish(self, runner: Runner) -> list[Individual]:
        """En iyiler ve ortalamaları yeni maçlarda baştan puanlanır: şanslı olan değil, iyi olan
        seçilsin. Sıralı döner, ilki kazanan."""
        elite = self.population[:self.cfg["elites"]]
        center = {k: statistics.fmean(e.genes[k] for e in elite) for k in self.bounds}
        finalists = [Individual(dict(g), born=b) for g, b in
                     [(e.genes, e.born) for e in elite] + [(center, self.generation)]]
        self.evaluate(finalists, self.cfg["final_matches"], runner)
        return finalists
