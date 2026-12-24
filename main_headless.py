r"""Çizimsiz koşu: tek maç ya da varsayılan kadronun ortalamaları (denge testi: main_balance.py).

Çalıştırma:
    .venv\Scripts\python main_headless.py --seconds 600 --seed 42 [--log]
    .venv\Scripts\python main_headless.py --runs 20          # 20 seed, kişilik ortalamaları
"""
import argparse
import time

from main_balance import print_sweep
from sim.agent import POLICE
from sim.balance import Roster, Sweep, load_world_configs, run_matches
from sim.balance_stats import Results
from sim.fmt import money
from sim.world import World


def single(seconds: float, seed, show_log: bool) -> None:
    w = World(seed=seed)
    t0 = time.perf_counter()
    w.run(seconds)
    took = time.perf_counter() - t0
    print(f"seed={w.seed}  {seconds:.0f} sn simülasyon {took:.2f} sn sürdü "
          f"(x{seconds / max(took, 1e-9):.0f} gerçek zaman)\n")
    print(f"{'Hırsız':10s} {'L':>1s} {'güvende':>12s} {'harcanan':>10s} {'taşınan':>10s} {'soygun':>6s} "
          f"{'yarım':>5s} {'kasa':>4s} {'b/g':>3s} {'satış':>5s} {'tutuklandı':>10s} {'Ö/Ö':>5s}")
    for a in w.leaderboard():
        i = a.inv
        print(f"{a.name:10s} {a.level:1d} {money(i.total_banked):>12s} {money(i.spent):>10s} "
              f"{money(i.carried_value):>10s} {i.robberies:6d} {i.aborted:5d} {i.vaults:4d} "
              f"{i.legendary_robberies:3d} {i.sales:5d} {i.arrested:10d} {i.kills:2d}/{i.deaths:<2d}")
    print(f"\n{'Polis':14s} {'L':>1s} {'tutuklama':>9s} {'kazanç':>12s} {'yenildi':>7s}")
    for a in sorted((x for x in w.agents if x.team == POLICE), key=lambda x: (-x.inv.arrest_income, x.id)):
        print(f"{a.name:14s} {a.level:1d} {a.inv.arrests:9d} {money(a.inv.arrest_income):>12s} "
              f"{a.inv.defeated:7d}")
    c = w.event_counts
    print(f"\nToplam: soygun {c['rob_done']}, yarım {c['abort']}, kaçış {c['flee']}, "
          f"çatışma {c['combat']}, tutuklama {c['arrest']}, polis yenildi {c['police_down']}, "
          f"saldırı {c['attack']}, ölüm {c['kill']}, pusu {c['ambush']}, kasa {c['vault_done']}, "
          f"banka/galeri {c['legendary_done']}, satış {c['sell']}, çıkış {c['exit']}, "
          f"alışveriş {c['shop']}, level atlama {c['level_up']}")
    rec = w.records.get("first_max_level")
    if rec:
        print(f"Rekor: level 3'e ilk ulaşan {rec[0]} ({rec[1]:.0f}. sn)")
    if show_log:
        print("\nSon olaylar:")
        for e in list(w.events)[-20:]:
            print(f"  {e.time:7.1f}  {e.text}")


def many(seconds: float, runs: int, first_seed: int) -> None:
    """Varsayılan kadronun ortalamaları (paralel, eventler kapalı). Taramalar: main_balance.py"""
    cfgs = load_world_configs(random_events=False)
    pers = cfgs["personalities"]
    roster = Roster.make(pers["thief_roster"], pers["police_roster"], pers)
    t0 = time.perf_counter()
    rows = run_matches([roster], list(range(first_seed, first_seed + runs)), [seconds], cfgs)
    print(f"{runs} maç x {seconds:.0f} sn, {time.perf_counter() - t0:.1f} sn sürdü.")
    print_sweep(Results(rows), Sweep("varsayilan", "Varsayılan kadro", (("", roster),), True),
                [seconds])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=600)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--runs", type=int, default=1, help=">1 ise farklı seedlerle tekrar ve kişilik özeti")
    ap.add_argument("--log", action="store_true", help="Son olayları da yazdır")
    args = ap.parse_args()
    if args.runs > 1:
        many(args.seconds, args.runs, args.seed or 0)
    else:
        single(args.seconds, args.seed, args.log)


if __name__ == "__main__":
    main()
