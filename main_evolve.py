r"""Hırsız evrimi: kişilik ve davranış değerlerini maçlardan öğrenir.

Çalıştırma:
    .venv\Scripts\python main_evolve.py                     # ayarlar: config/evolve.json
    .venv\Scripts\python main_evolve.py --generations 3 --matches 28    # kısa deneme
Sonuç reports/evrim_<tarih>/evrim.json dosyasına her nesilde yazılır. Oyunun ayarlarını
değiştirmez; kazananı kadroya eklemek için config/personalities.json -> thief_types.
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from sim.balance import load_world_configs
from sim.config import ROOT, load_config
from sim.evolve import Evolution, Runner, handmade
from sim.fmt import money

BASE_TYPES = ("Güvenli", "Agresif", "Pusucu")


def genes_text(g: dict) -> str:
    return "  ".join(f"{k} {v:.2f}" for k, v in g.items())


def main(argv=None) -> None:
    cfg = load_config("evolve")
    ap = argparse.ArgumentParser(description="Hırsız evrimi")
    ap.add_argument("--generations", type=int, default=cfg["generations"])
    ap.add_argument("--matches", type=int, default=cfg["matches_per_generation"], help="nesil başına maç")
    ap.add_argument("--final-matches", type=int, default=cfg["final_matches"])
    ap.add_argument("--seconds", type=int, default=cfg["seconds"])
    ap.add_argument("--seed", type=int, default=cfg["seed"])
    ap.add_argument("--workers", type=int, default=0, help="0 = otomatik")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    if min(a.generations, a.matches, a.final_matches, a.seconds) < 1:
        ap.error("nesil, maç ve süre en az 1 olmalı")
    cfg.update(generations=a.generations, matches_per_generation=a.matches, seconds=a.seconds,
               seed=a.seed, final_matches=a.final_matches)
    cfgs = load_world_configs(random_events=True)
    fixed = handmade(cfgs["personalities"], cfgs["ai_thief"], BASE_TYPES)
    evo = Evolution(cfg, fixed, team_size=sum(cfgs["personalities"]["thief_roster"].values()))
    out = a.out or ROOT / "reports" / datetime.now().strftime("evrim_%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)

    def save(champions=()):
        (out / "evrim.json").write_text(json.dumps(
            {"ayar": cfg, "gecmis": evo.history, "kazananlar": [vars(c) for c in champions]},
            ensure_ascii=False, indent=1), encoding="utf-8")

    t0 = time.perf_counter()
    with Runner(cfgs, a.workers) as runner:
        for _ in range(a.generations):
            i = evo.step(runner)
            save()
            fixed_txt = (f"  eldekiler {money(i['handmade_banked'])}" if i["handmade_banked"] is not None
                         else "")
            print(f"nesil {i['generation'] + 1:2d}/{a.generations}  evrim {money(i['evolved_banked'])}"
                  f"{fixed_txt}  yarım {i['evolved_aborted']:.1f}  fikir {i['evolved_switches']:.0f}  "
                  f"[{time.perf_counter() - t0:.0f} sn]\n    en iyiler: {genes_text(i['elite_genes'])}",
                  flush=True)
        champions = evo.finish(runner)
    save(champions)
    print("\nFinal (yeni maçlar, maç ortalamasına göre fark):")
    for c in champions[:5]:
        print(f"  {c.score:+9.0f} $  ({c.n:.0f} maç)  {genes_text(c.genes)}")
    print(f"\n{time.perf_counter() - t0:.0f} sn. Kayıt: {out / 'evrim.json'}")


if __name__ == "__main__":
    main()
