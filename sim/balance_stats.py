"""Denge testi istatistikleri: %95 güven aralıkları ve eşleştirilmiş karşılaştırmalar.

Bağımsız örnek MAÇTIR, karakter değil: aynı maçtaki hırsızlar birbirini etkiler. Bu yüzden
önce maç içinde kişilik ortalaması alınır, güven aralığı maçlar arasından hesaplanır.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass

Z95 = statistics.NormalDist().inv_cdf(0.975)


@dataclass(frozen=True)
class Est:
    """Ortalama ± yarı genişlik (%95). n = maç sayısı."""
    mean: float
    half: float
    n: int

    @property
    def lo(self) -> float:
        return self.mean - self.half

    @property
    def hi(self) -> float:
        return self.mean + self.half


def t95(df: int) -> float:
    """Student t %97,5 noktası. df 1-4 tablodan, sonrası Cornish-Fisher açılımı (hata < %0,5)."""
    if df < 1:
        return math.inf
    if df <= 4:
        return (12.706, 4.303, 3.182, 2.776)[df - 1]
    z = Z95
    return (z + (z**3 + z) / (4 * df) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)
            + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * df**3))


def mean_ci(xs) -> Est:
    xs = list(xs)
    if not xs:
        return Est(math.nan, math.nan, 0)
    if len(xs) == 1:
        return Est(xs[0], math.inf, 1)
    return Est(statistics.fmean(xs), t95(len(xs) - 1) * statistics.stdev(xs) / len(xs) ** 0.5,
               len(xs))


def wilson(wins: int, tries: int) -> tuple[float, float, float] | None:
    """Oran ve %95 Wilson aralığı (az denemede de anlamlı). Deneme yoksa None."""
    if not tries:
        return None
    p, z2 = wins / tries, Z95**2
    mid = (p + z2 / (2 * tries)) / (1 + z2 / tries)
    half = Z95 * math.sqrt(p * (1 - p) / tries + z2 / (4 * tries**2)) / (1 + z2 / tries)
    return p, max(0.0, mid - half), min(1.0, mid + half)


class Results:
    """run_matches satırlarını (kadro, süre, takım, kişilik) bazında sorgular."""

    def __init__(self, rows: list[dict]):
        self._g: dict = defaultdict(lambda: defaultdict(list))
        self._types: dict = defaultdict(dict)
        for r in rows:
            self._g[r["roster"], r["t"], r["team"], r["type"]][r["seed"]].append(r)
            self._types[r["roster"], r["team"]][r["type"]] = None

    def types(self, roster: str, team: str) -> list[str]:
        return list(self._types[roster, team])

    def per_match(self, roster, t, team, typ, metric) -> dict[int, float]:
        """seed -> o maçta kişi başına ortalama."""
        return {s: statistics.fmean(r[metric] for r in rs)
                for s, rs in self._g[roster, t, team, typ].items()}

    def est(self, roster, t, team, typ, metric) -> Est:
        return mean_ci(self.per_match(roster, t, team, typ, metric).values())

    def total(self, roster, t, team, typ, metric) -> int:
        return sum(r[metric] for rs in self._g[roster, t, team, typ].values() for r in rs)

    def level2(self, roster, t, team, typ) -> tuple[Est, float | None]:
        """Level 2'ye ulaşan kişi oranı ve ulaşanların ortanca süresi (sn)."""
        g = self._g[roster, t, team, typ]
        share = mean_ci(statistics.fmean(r["level2_time"] is not None for r in rs)
                        for rs in g.values())
        times = [r["level2_time"] for rs in g.values() for r in rs if r["level2_time"] is not None]
        return share, statistics.median(times) if times else None

    def type_diff(self, roster, t, team, a, b, metric) -> Est:
        """Aynı maç içinde a - b farkı."""
        xa = self.per_match(roster, t, team, a, metric)
        xb = self.per_match(roster, t, team, b, metric)
        return mean_ci(xa[s] - xb[s] for s in xa if s in xb)

    def roster_diff(self, r1, r2, t, team, typ, metric) -> Est:
        """Aynı seed'ler üzerinde r1 - r2 farkı."""
        x1, x2 = (self.per_match(r, t, team, typ, metric) for r in (r1, r2))
        return mean_ci(x1[s] - x2[s] for s in x1 if s in x2)

    def leaders(self, roster, t, team="thief", metric="banked") -> list[str]:
        """En yüksek ortalamalı kişilik ve ondan ayırt edilemeyenler. Tek isim = net kazanan."""
        types = self.types(roster, team)
        means = {x: self.est(roster, t, team, x, metric).mean for x in types}
        order = sorted(types, key=lambda x: -means[x])
        top = order[0]
        return [top] + [x for x in order[1:]
                        if not self.type_diff(roster, t, team, top, x, metric).lo > 0]
