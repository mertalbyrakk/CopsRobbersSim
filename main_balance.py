r"""Denge testi: kadroları aynı seed'lerle paralel oynatır, tablo ve HTML rapor üretir.

Çalıştırma:
    .venv\Scripts\python main_balance.py                       # config/balance.json'daki taramalar
    .venv\Scripts\python main_balance.py --sweep agresif --runs 20
    .venv\Scripts\python main_balance.py --sweep hepsi --no-events
"""
import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from sim.balance import (Sweep, auto_workers, build_sweep, load_world_configs, run_matches)
from sim.balance_stats import Results, wilson
from sim.config import ROOT, load_config
from sim.fmt import money
from tools.balance_html import leader_text, minutes, render

THIEF_METRICS = ("banked", "level", "robberies", "aborted", "vaults", "sales", "arrested", "deaths",
                 "kills", "ambushes", "police_beaten", "switches", "spent", "bank_tries", "bank_wins",
                 "gallery_tries", "gallery_wins")
POLICE_METRICS = ("arrests", "income", "defeated", "level")


def _progress(done: int, total: int) -> None:
    if sys.stderr.isatty() or done == total or done % max(1, total // 10) == 0:
        print(f"\r{done}/{total} maç", end="\n" if done == total or not sys.stderr.isatty() else "",
              file=sys.stderr, flush=True)


def print_sweep(res: Results, sw: Sweep, times: list[int]) -> None:
    for t in times:
        print(f"\n== {sw.title}, {minutes(t)} (kişi başına, ± %95) ==")
        print(f"{'Hırsız':10s} {'güvende':>24s} {'level':>5s} {'L2 %':>5s} {'soygun':>6s} "
              f"{'yarım':>6s} {'tutuk.':>6s} {'öldü':>5s} {'öldürdü':>7s} {'banka':>7s} {'galeri':>7s}")
        for label, r in sw.points:
            print(f"-- {r.thief_label if sw.ordered else label}  → {leader_text(res, r.key, t)}")
            for typ in res.types(r.key, "thief"):
                def m(metric):
                    return res.est(r.key, t, "thief", typ, metric).mean

                def ratio(kind):
                    wins, tries = (res.total(r.key, t, "thief", typ, f"{kind}_{x}")
                                   for x in ("wins", "tries"))
                    return f"{wins}/{tries}"
                b = res.est(r.key, t, "thief", typ, "banked")
                print(f"{typ:10s} {money(b.mean):>12s} ± {money(b.half) if b.n > 1 else '—':>9s} "
                      f"{m('level'):5.2f} {res.level2(r.key, t, 'thief', typ)[0].mean * 100:5.0f} "
                      f"{m('robberies'):6.1f} {m('aborted'):6.1f} {m('arrested'):6.1f} "
                      f"{m('deaths'):5.1f} {m('kills'):7.1f} {ratio('bank'):>7s} {ratio('gallery'):>7s}")
            for typ in res.types(r.key, "police"):
                a, inc = (res.est(r.key, t, "police", typ, x) for x in ("arrests", "income"))
                print(f"  {typ:12s} tutuklama {a.mean:5.1f}   kazanç {money(inc.mean):>11s} "
                      f"± {money(inc.half) if inc.n > 1 else '—'}")


def print_variants(res: Results, sw: Sweep, t: int) -> None:
    """Ayar denemesi özeti: başarı oranları ve ilk satıra göre eşleştirilmiş farklar."""
    base = sw.points[0][1].key
    types = res.types(base, "thief")
    print(f"\n== {sw.title}: özet, {minutes(t)} (farklar '{sw.points[0][0]}' satırına göre, ± %95) ==")
    for label, r in sw.points:
        cells = []
        for kind, name in (("bank", "banka"), ("gallery", "galeri")):
            wins, tries = (sum(res.total(r.key, t, "thief", x, f"{kind}_{m}") for x in types)
                           for m in ("wins", "tries"))
            q = wilson(wins, tries)
            cells.append(f"{name} {wins}/{tries}"
                         + (f" %{q[0] * 100:.0f} ({q[1] * 100:.0f}-{q[2] * 100:.0f})" if q else ""))
        print(f"{label:26s} {cells[0]:28s} {cells[1]:30s} → {leader_text(res, r.key, t)}")
        if r.key != base:
            diffs = [f"{x} {e.mean / 1000:+.0f} ± {e.half / 1000:.0f} bin" for x in types
                     for e in [res.roster_diff(r.key, base, t, "thief", x, "banked")]]
            arrests = [f"{x} {e.mean:+.1f} ± {e.half:.1f}" for x in res.types(base, "police")
                       for e in [res.roster_diff(r.key, base, t, "police", x, "arrests")]]
            print(f"{'':26s} para: {', '.join(diffs)} | tutuklama: {', '.join(arrests)}")


def write_csvs(out: Path, rows: list[dict], res: Results, sweeps: list[Sweep],
               times: list[int]) -> None:
    """utf-8-sig: Excel Türkçe karakterleri doğru açsın."""
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(out / "maclar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)
    with open(out / "ozet.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["tarama", "kadro", "sure_sn", "taraf", "kisilik", "olcut", "ortalama",
                    "alt95", "ust95", "mac"])
        for sw in sweeps:
            for _, r in sw.points:
                for t in times:
                    for team, metrics in (("thief", THIEF_METRICS), ("police", POLICE_METRICS)):
                        for typ in res.types(r.key, team):
                            for m in metrics:
                                e = res.est(r.key, t, team, typ, m)
                                w.writerow([sw.name, r.key, t, team, typ, m, round(e.mean, 4),
                                            round(e.lo, 4), round(e.hi, 4), e.n])
                        if team == "thief":
                            for typ in res.types(r.key, team):
                                for k in ("bank", "gallery"):
                                    tries = res.total(r.key, t, team, typ, f"{k}_tries")
                                    q = wilson(res.total(r.key, t, team, typ, f"{k}_wins"), tries)
                                    if q:
                                        w.writerow([sw.name, r.key, t, team, typ,
                                                    f"{k}_success", *(round(v, 4) for v in q), ""])


def main(argv=None) -> None:
    bal = load_config("balance")
    ap = argparse.ArgumentParser(description="Paralel denge testi")
    ap.add_argument("--sweep", nargs="+", default=bal["default_sweeps"],
                    help=f"taramalar: {', '.join(bal['sweeps'])} ya da hepsi (kadro taramaları)")
    ap.add_argument("--runs", type=int, default=bal["runs"], help="kadro başına maç (seed) sayısı")
    ap.add_argument("--seconds", type=int, default=bal["seconds"], help="maç süresi (sim. sn)")
    ap.add_argument("--first-seed", type=int, default=bal["first_seed"])
    ap.add_argument("--workers", type=int, default=bal["workers"], help="0 = otomatik")
    ap.add_argument("--no-events", action="store_true", help="rastgele eventler kapalı")
    ap.add_argument("--out", type=Path, default=None, help="rapor klasörü")
    args = ap.parse_args(argv)
    if args.runs < 1 or args.seconds < 1 or args.workers < 0:
        ap.error("--runs ve --seconds en az 1, --workers en az 0 olmalı")

    events = bal["random_events"] and not args.no_events
    cfgs = load_world_configs(events)
    names = [n for n, s in bal["sweeps"].items() if "variants" not in s] if "hepsi" in args.sweep else args.sweep
    try:
        sweeps = [build_sweep(n, bal, cfgs["personalities"]) for n in names]
    except ValueError as e:
        ap.error(str(e))
    times = [t for t in bal["checkpoints_sec"] if t < args.seconds] + [args.seconds]
    rosters = list(dict.fromkeys(r for sw in sweeps for _, r in sw.points))
    seeds = list(range(args.first_seed, args.first_seed + args.runs))
    workers = args.workers or auto_workers()
    info = (f"{len(rosters)} kadro × {args.runs} maç × {args.seconds / 60:g} dk, seed "
            f"{seeds[0]}–{seeds[-1]}, rastgele eventler {'açık' if events else 'kapalı'}")
    print(f"{info}, {workers} süreç", flush=True)

    t0 = time.perf_counter()
    rows = run_matches(rosters, seeds, times, cfgs, workers, _progress)
    took = time.perf_counter() - t0
    res = Results(rows)
    for sw in sweeps:
        print_sweep(res, sw, times)
        if "variants" in bal["sweeps"][sw.name]:
            print_variants(res, sw, times[-1])

    out = args.out or ROOT / "reports" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    write_csvs(out, rows, res, sweeps, times)
    (out / "ayarlar.json").write_text(json.dumps({"kosu": info, "ayarlar": cfgs},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "rapor.html").write_text(
        render(res, sweeps, times, [t for t in cfgs["personalities"]["thief_types"]        # sadece bu koşuda oynayanlar
                                     if any(t in dict(r.thieves) for sw in sweeps for _, r in sw.points)], info),
        encoding="utf-8")
    print(f"\n{took:.0f} sn sürdü. Rapor: {out / 'rapor.html'}")


if __name__ == "__main__":
    main()
