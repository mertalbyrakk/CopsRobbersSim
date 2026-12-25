r"""İki taraflı evrim: hırsızlar ve polisler birbirine karşı oynayarak öğrenir.

Çalıştırma:
    .venv\Scripts\python main_evolve.py                     # ayarlar: config/evolve.json
    .venv\Scripts\python main_evolve.py --fixed-police      # sadece hırsızlar öğrenir
    .venv\Scripts\python main_evolve.py --generations 3 --matches 28    # kısa deneme
Sonuç reports/evrim_<tarih>/evrim.json dosyasına her nesilde yazılır. Oyunun ayarlarını
değiştirmez; kazananı kadroya eklemek için config/personalities.json -> *_types.
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from sim.balance import load_world_configs
from sim.config import ROOT, load_config
from sim.evolve import Evolution, Runner, handmade_police, handmade_thieves
from sim.fmt import money


def genes_text(g: dict) -> str:
    return "  ".join(f"{k} {v:.2f}" for k, v in g.items())


def show_money(v) -> str:
    return "-" if v is None else money(v)


def main(argv=None) -> None:
    cfg = load_config("evolve")
    ap = argparse.ArgumentParser(description="Hırsız ve polis evrimi")
    ap.add_argument("--generations", type=int, default=cfg["generations"])
    ap.add_argument("--matches", type=int, default=cfg["matches_per_generation"], help="nesil başına maç")
    ap.add_argument("--final-matches", type=int, default=cfg["final_matches"])
    ap.add_argument("--seconds", type=int, default=cfg["seconds"])
    ap.add_argument("--seed", type=int, default=cfg["seed"])
    ap.add_argument("--fixed-police", action="store_true", help="polisler öğrenmesin")
    ap.add_argument("--workers", type=int, default=0, help="0 = otomatik")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    if min(a.generations, a.matches, a.final_matches, a.seconds) < 1:
        ap.error("nesil, maç ve süre en az 1 olmalı")
    cfg.update(generations=a.generations, matches_per_generation=a.matches, seconds=a.seconds,
               seed=a.seed, final_matches=a.final_matches,
               learn_police=cfg["learn_police"] and not a.fixed_police)
    cfgs = load_world_configs(random_events=True)
    pers = cfgs["personalities"]
    evo = Evolution(cfg, handmade_thieves(pers, cfgs["ai_thief"]),
                    handmade_police(pers, cfgs["ai_police"]),
                    team_size=sum(pers["thief_roster"].values()))
    out = a.out or ROOT / "reports" / datetime.now().strftime("evrim_%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)

    def save(thieves=(), police=()):
        (out / "evrim.json").write_text(json.dumps(
            {"ayar": cfg, "gecmis": evo.history, "hirsizlar": [vars(c) for c in thieves],
             "polisler": [vars(c) for c in police]}, ensure_ascii=False, indent=1), encoding="utf-8")

    t0 = time.perf_counter()
    with Runner(cfgs, a.workers) as runner:
        for _ in range(a.generations):
            i = evo.step(runner)
            save()
            print(f"nesil {i['generation'] + 1:2d}/{a.generations}  "
                  f"hırsız {show_money(i['evolved_banked'])} (eldeki {show_money(i['handmade_banked'])})  "
                  f"polis takımı {show_money(i['evolved_police'])} (eldeki {show_money(i['handmade_police'])})  "
                  f"fikir {i['evolved_switches']:.0f}  [{time.perf_counter() - t0:.0f} sn]\n"
                  f"    hırsız: {genes_text(i['thief_genes'])}", flush=True)
            if i["police_genes"]:
                print(f"    polis:  {genes_text(i['police_genes'])}", flush=True)
        thieves, police = evo.finish(runner)
    save(thieves, police)
    for title, group in (("hırsızlar", thieves), ("polis takımları", police)):
        if group:
            print(f"\nFinal, {title} (yeni maçlar, ortalamaya göre fark):")
            for c in group[:5]:
                print(f"  {c.score:+9.0f} $  ({c.n:.0f} maç)  {genes_text(c.genes)}")
    print(f"\n{time.perf_counter() - t0:.0f} sn. Kayıt: {out / 'evrim.json'}")


if __name__ == "__main__":
    main()
