"""Denge testi: çizimsiz, paralel koşu (pygame yok).

Bir kadro N seed ile oynatılır; her kadro aynı seed setini kullandığı için başlangıç
yerleri ve event takvimi kadrolar arasında aynıdır. Her maç kendi sürecinde baştan sona
deterministiktir, bu yüzden işçi sayısı sonucu değiştirmez.

İstatistikler: sim/balance_stats.py, komut satırı: main_balance.py
"""
from __future__ import annotations

import copy
import ctypes
import multiprocessing as mp
import os
import sys
from dataclasses import dataclass

from .agent import POLICE, THIEF, Agent
from .ai_police import PoliceAI
from .ai_thief import ThiefAI
from .config import load_config
from .world import World

WORLD_CONFIGS = ("sim", "rules", "venues", "personalities", "combat", "economy", "events",
                 "ai_thief", "ai_police")
BANK, GALLERY = "Merkez bankası", "Sanat galerisi"


@dataclass(frozen=True)
class Roster:
    """Kadro ve (varsa) denenen ayar değişiklikleri. Sıra personalities.json'daki tür
    sırasıdır: aynı kadro her zaman aynı maçı verir."""
    thieves: tuple[tuple[str, int], ...]
    police: tuple[tuple[str, int], ...]
    changes: tuple[tuple[str, object], ...] = ()     # ("ai_police.alarm.max_responders", 2)

    @staticmethod
    def make(thieves: dict, police: dict, pers_cfg: dict, changes: dict | None = None) -> "Roster":
        def canon(counts, types, what):
            unknown = set(counts) - set(types)
            if unknown:
                raise ValueError(f"bilinmeyen {what} kişiliği: {', '.join(sorted(unknown))}")
            return tuple((t, int(counts[t])) for t in types if counts.get(t))
        return Roster(canon(thieves, pers_cfg["thief_types"], "hırsız"),
                      canon(police, pers_cfg["police_types"], "polis"),
                      tuple(sorted((changes or {}).items())))

    @property
    def key(self) -> str:
        return " | ".join([self.thief_label, self.police_label,
                           *(f"{k}={v}" for k, v in self.changes)])

    @property
    def thief_label(self) -> str:
        return " + ".join(f"{n} {t}" for t, n in self.thieves)

    @property
    def police_label(self) -> str:
        return " + ".join(f"{n} {t}" for t, n in self.police)


@dataclass(frozen=True)
class Sweep:
    name: str
    title: str
    points: tuple[tuple[str, Roster], ...]   # (eksendeki etiket, kadro)
    ordered: bool                            # eksen sayısal mı (çizgiyle bağlanabilir)


def build_sweep(name: str, bal_cfg: dict, pers_cfg: dict) -> Sweep:
    sweeps = bal_cfg["sweeps"]
    if name not in sweeps:
        raise ValueError(f"'{name}' taraması yok; olanlar: {', '.join(sweeps)}")
    sc = sweeps[name]
    d_thief, d_police = pers_cfg["thief_roster"], pers_cfg["police_roster"]
    if "police_rosters" in sc:
        rosters = [Roster.make(d_thief, p, pers_cfg) for p in sc["police_rosters"]]
        return Sweep(name, sc["title"], tuple((r.police_label, r) for r in rosters), False)
    if "variants" in sc:            # aynı kadro, farklı ayarlar
        return Sweep(name, sc["title"],
                     tuple((label, Roster.make(d_thief, d_police, pers_cfg, ch))
                           for label, ch in sc["variants"].items()), False)
    points = []
    for n in sc["counts"]:
        left, rest = bal_cfg["thief_total"] - n, sc["rest"]
        if left < 0:
            raise ValueError(f"{name}: {n} kişi, toplam {bal_cfg['thief_total']} kişiden fazla")
        counts = {sc["vary"]: n}
        for i, t in enumerate(rest):
            counts[t] = left // len(rest) + (1 if i < left % len(rest) else 0)
        points.append((str(n), Roster.make(counts, d_police, pers_cfg)))
    return Sweep(name, sc["title"], tuple(points), True)


# --- tek maç ------------------------------------------------------------
def snapshot(a: Agent) -> dict:
    """Karakterin o ana kadarki ölçümleri (hepsi maç başından beri birikimli)."""
    i = a.inv
    row = {"team": a.team, "type": a.personality.type_name, "name": a.name, "level": a.level,
           "level2_time": i.level_times.get(2)}
    if a.team == THIEF:
        row.update(
            banked=i.total_banked, spent=i.spent, robberies=i.robberies, aborted=i.aborted,
            vaults=i.vaults, sales=i.sales, arrested=i.arrested, kills=i.kills, deaths=i.deaths,
            ambushes=i.ambushes, police_beaten=i.police_beaten,
            switches=a.memory.get("switches", 0),       # yoldayken plan değiştirme
            bank_tries=i.legendary_tries.get(BANK, 0), bank_wins=i.legendary_wins.get(BANK, 0),
            gallery_tries=i.legendary_tries.get(GALLERY, 0),
            gallery_wins=i.legendary_wins.get(GALLERY, 0))
    else:
        row.update(arrests=i.arrests, income=i.arrest_income, defeated=i.defeated)
    return row


def apply_changes(cfgs: dict, changes) -> None:
    """'dosya.alan.alt_alan' yollarındaki değerleri değiştirir. Olmayan yol hatadır: yazım
    yanlışı sessizce etkisiz bir deneye dönüşmesin."""
    for path, value in changes:
        *parents, last = path.split(".")
        d = cfgs
        for k in parents:
            d = d.get(k) if isinstance(d, dict) else None
        if not isinstance(d, dict) or last not in d:
            raise ValueError(f"ayar bulunamadı: {path}")
        d[last] = value


def play(roster: Roster, seed: int, checkpoints: list[int], cfgs: dict) -> list[dict]:
    """Bir maç oynatır, her ölçüm anında karakter başına bir satır döner."""
    c = copy.deepcopy(cfgs)
    apply_changes(c, roster.changes)
    c["personalities"]["thief_roster"] = dict(roster.thieves)
    c["personalities"]["police_roster"] = dict(roster.police)
    w = World(cfg=c["sim"], seed=seed, rules_cfg=c["rules"], venues_cfg=c["venues"],
              personalities_cfg=c["personalities"], combat_cfg=c["combat"],
              economy_cfg=c["economy"], events_cfg=c["events"],
              controllers={THIEF: ThiefAI(c["ai_thief"]), POLICE: PoliceAI(c["ai_police"])})
    dt, rows = w.cfg["tick_dt"], []
    for t in sorted(checkpoints):
        while w.tick_count < round(t / dt):
            w.tick(dt)
        rows += [{"roster": roster.key, "seed": seed, "t": t, **snapshot(a)} for a in w.agents]
    return rows


# --- paralel koşu -------------------------------------------------------
_shared: dict = {}


def _init_worker(cfgs: dict, checkpoints: list[int]) -> None:
    _shared.update(cfgs=cfgs, checkpoints=checkpoints)
    if sys.platform == "win32":     # düşük öncelik: test sırasında bilgisayar akıcı kalsın
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)      # BELOW_NORMAL


def _work(job: tuple[Roster, int]) -> list[dict]:
    roster, seed = job
    try:
        return play(roster, seed, _shared["checkpoints"], _shared["cfgs"])
    except Exception as e:
        raise RuntimeError(f"maç çöktü: kadro '{roster.key}', seed {seed}: {e!r}") from e


def auto_workers() -> int:
    return max(1, (os.cpu_count() or 2) // 2 - 2)


def load_world_configs(random_events: bool) -> dict:
    """Ayarlar bir kez okunur: koşu sürerken dosya değişse de bütün maçlar aynı ayarla oynanır."""
    cfgs = {n: load_config(n) for n in WORLD_CONFIGS}
    cfgs["events"]["random"]["enabled"] = random_events
    return cfgs


def run_matches(rosters: list[Roster], seeds: list[int], checkpoints: list[int], cfgs: dict,
                workers: int = 0, progress=None) -> list[dict]:
    """Her kadroyu her seed ile oynatır. Tekrarlanan kadro bir kez oynanır. Satırlar
    (kadro, seed) sırasındadır; işçi sayısına bağlı değildir."""
    rosters = list(dict.fromkeys(rosters))
    jobs = [(r, s) for r in rosters for s in seeds]
    workers = min(workers or auto_workers(), len(jobs))
    out: list[list[dict]] = []

    def collect(results):
        for n, rows in enumerate(results, 1):
            out.append(rows)
            if progress:
                progress(n, len(jobs))

    if workers <= 1:
        collect(play(r, s, checkpoints, cfgs) for r, s in jobs)
    else:
        with mp.get_context("spawn").Pool(workers, _init_worker, (cfgs, checkpoints)) as pool:
            collect(pool.imap(_work, jobs))
    return [row for rows in out for row in rows]
