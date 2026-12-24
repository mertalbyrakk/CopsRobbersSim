r"""Çizimsiz koşu. İleride paralel denge testinin temeli olacak.

Çalıştırma:
    .venv\Scripts\python main_headless.py --seconds 600 --seed 42 [--log]
    .venv\Scripts\python main_headless.py --runs 20          # 20 seed, kişilik ortalamaları
"""
import argparse
import statistics
import time
from collections import defaultdict

from sim.agent import POLICE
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


def _ci(xs):
    return 1.96 * statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0


def many(seconds: float, runs: int, first_seed: int) -> None:
    rows = defaultdict(lambda: defaultdict(list))
    cops = defaultdict(lambda: defaultdict(list))
    t0 = time.perf_counter()
    for seed in range(first_seed, first_seed + runs):
        w = World(seed=seed)
        w.run(seconds)
        for a in w.agents:
            i = a.inv
            if a.team == POLICE:
                r = cops[a.personality.type_name]
                r["income"].append(i.arrest_income)
                r["arrests"].append(i.arrests)
                r["defeated"].append(i.defeated)
                r["level"].append(a.level)
                continue
            r = rows[a.personality.type_name]
            r["banked"].append(i.total_banked)
            r["rob"].append(i.robberies)
            r["abort"].append(i.aborted)
            r["vault"].append(i.vaults)
            r["leg"].append(i.legendary_robberies)
            r["sales"].append(i.sales)
            r["arrested"].append(i.arrested)
            r["kills"].append(i.kills)
            r["deaths"].append(i.deaths)
            r["ambush"].append(i.ambushes)
            r["level"].append(a.level)
            r["spent"].append(i.spent)
            if 2 in i.level_times:
                r["lvl2"].append(i.level_times[2])
    took = time.perf_counter() - t0
    mean = statistics.fmean
    print(f"{runs} maç x {seconds:.0f} sn, {took:.1f} sn sürdü. Kişi başına ortalama "
          f"(± %95 güven aralığı, kaba):\n")
    print(f"{'Hırsız':10s} {'güvende':>22s} {'soygun':>7s} {'yarım':>6s} {'kasa':>5s} {'b/g':>5s} "
          f"{'satış':>6s} {'tutuklandı':>10s} {'öldürdü':>8s} {'öldü':>5s} {'pusu':>5s} "
          f"{'level':>6s} {'harcanan':>10s}  ilk level 2")
    for name, r in rows.items():
        b = r["banked"]
        lvl2 = (f"{mean(r['lvl2']):.0f}. sn ({len(r['lvl2'])}/{len(b)} kişi)" if r["lvl2"] else "—")
        print(f"{name:10s} {money(mean(b)):>12s} ± {money(_ci(b)):>8s} {mean(r['rob']):7.1f} "
              f"{mean(r['abort']):6.1f} {mean(r['vault']):5.1f} {mean(r['leg']):5.2f} "
              f"{mean(r['sales']):6.1f} {mean(r['arrested']):10.1f} {mean(r['kills']):8.1f} "
              f"{mean(r['deaths']):5.1f} {mean(r['ambush']):5.1f} {mean(r['level']):6.2f} "
              f"{money(mean(r['spent'])):>10s}  {lvl2}")
    print(f"\n{'Polis':12s} {'kazanç':>22s} {'tutuklama':>10s} {'yenildi':>8s} {'level':>6s}")
    for name, r in cops.items():
        inc = r["income"]
        print(f"{name:12s} {money(mean(inc)):>12s} ± {money(_ci(inc)):>8s} "
              f"{mean(r['arrests']):10.1f} {mean(r['defeated']):8.2f} {mean(r['level']):6.2f}")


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
