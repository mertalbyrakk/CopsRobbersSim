"""Denge testi raporu: tek dosyalık HTML (dış bağlantı ve ek paket yok, grafikler SVG)."""
from __future__ import annotations

import html
import json
import math

from sim.balance import Sweep
from sim.balance_stats import Est, Results, wilson
from sim.fmt import money

esc = html.escape
W, H, ML, MR, MT, MB = 760, 320, 64, 16, 14, 46      # grafik ölçüleri

CSS = """
:root{color-scheme:light;--page:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;
--axis:#c2c2c2;--border:rgba(11,11,11,.1);--s0:#257de0;--s1:#f47230;--s2:#00b894}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--surface:#191919;
--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.1);
--s0:#338ced;--s1:#e76624;--s2:#00a888}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:1080px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 4px}h3{font-size:15px;margin:22px 0 6px}
p{margin:4px 0 12px;max-width:75ch}.sub{color:var(--ink2)}
.filter{display:flex;gap:8px;align-items:center;margin:20px 0 0}
.filter button{font:inherit;padding:5px 14px;border:1px solid var(--axis);border-radius:6px;
background:var(--surface);color:var(--ink);cursor:pointer}
.filter button[aria-pressed=true]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:16px;
margin:10px 0;overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:6px 10px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--grid);
font-variant-numeric:tabular-nums}
th{color:var(--ink2);font-weight:500}th:first-child,td:first-child,td.l,th.l{text-align:left}
tr.new td{border-top:1px solid var(--axis)}tr:last-child td{border-bottom:0}
.pm{color:var(--ink2)}
.legend{display:flex;gap:18px;font-size:13.5px;margin-bottom:4px}
.key{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px;vertical-align:-1px}
svg{display:block;width:100%;min-width:560px;height:auto}
svg text{fill:var(--ink2);font-size:12px;font-family:inherit}
.hit{fill:transparent;outline:none}.hit:hover,.hit:focus{fill:var(--ink);fill-opacity:.05}
#tip{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--axis);
border-radius:8px;padding:8px 12px;font-size:13px;box-shadow:0 4px 16px rgba(0,0,0,.15);display:none;z-index:9}
#tip b{font-variant-numeric:tabular-nums}
[hidden]{display:none!important}
"""

JS = """
const tip=document.getElementById('tip');
function show(e,x,y){const d=JSON.parse(e.dataset.tip);tip.replaceChildren();
 const h=document.createElement('div');h.textContent=d.title;tip.append(h);
 for(const r of d.rows){const p=document.createElement('div'),k=document.createElement('span'),
  b=document.createElement('b');k.className='key';k.style.background='var(--s'+r[0]+')';
  b.textContent=r[2];p.append(k,b,' '+r[1]);tip.append(p)}
 tip.style.display='block';
 tip.style.left=Math.min(x+14,innerWidth-tip.offsetWidth-8)+'px';
 tip.style.top=Math.max(8,Math.min(y+14,innerHeight-tip.offsetHeight-8))+'px'}
for(const e of document.querySelectorAll('.hit')){
 e.addEventListener('pointermove',v=>show(e,v.clientX,v.clientY));
 e.addEventListener('pointerleave',()=>tip.style.display='none');
 e.addEventListener('focus',()=>{const r=e.getBoundingClientRect();show(e,r.left,r.top)});
 e.addEventListener('blur',()=>tip.style.display='none')}
const btns=[...document.querySelectorAll('.filter button')];
function pick(t){for(const b of btns)b.setAttribute('aria-pressed',b.dataset.t===t);
 for(const s of document.querySelectorAll('[data-at]'))s.hidden=s.dataset.at!==t}
for(const b of btns)b.addEventListener('click',()=>pick(b.dataset.t));
"""


def num(v: float, d: int = 1) -> str:
    return f"{v:.{d}f}".replace(".", ",")


def pm(e: Est, fmt) -> str:
    """Ortalama ± yarı genişlik; tek maçta aralık hesaplanamaz."""
    if not e.n:
        return "—"
    return fmt(e.mean) + (f' <span class="pm">± {fmt(e.half)}</span>' if e.n > 1 else "")


def minutes(t: float) -> str:
    return f"{num(t / 60, 0 if t % 60 == 0 else 1)}. dk"


def rate(wins: int, tries: int) -> str:
    w = wilson(wins, tries)
    if w is None:
        return "deneme yok"
    return (f'{wins}/{tries} · %{w[0] * 100:.0f} '
            f'<span class="pm">(%{w[1] * 100:.0f}–{w[2] * 100:.0f})</span>')


def table(head: list[str], rows: list[tuple[bool, list[str]]], left: int = 1) -> str:
    """rows: (yeni grup mu, hücreler). Hücreler hazır HTML'dir. İlk `left` sütun sola yaslı."""
    cls = [' class="l"' if i < left else "" for i in range(len(head))]
    out = ["<table><thead><tr>", *(f"<th{c}>{esc(h)}</th>" for c, h in zip(cls, head)),
           "</tr></thead><tbody>"]
    for new, cells in rows:
        out.append(f'<tr{" class=new" if new else ""}>'
                   + "".join(f"<td{c}>{x}</td>" for c, x in zip(cls, cells)) + "</tr>")
    return "".join(out) + "</tbody></table>"


def _ticks(top: float) -> list[float]:
    raw = max(top, 1) / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    return [step * i for i in range(math.ceil(max(top, 1) / step) + 1)]


def chart(res: Results, sweep: Sweep, t: int, colors: dict[str, int]) -> str:
    """Kişi başına güvene alınan para, kişilik başına bir seri, %95 hata çubuklarıyla."""
    types = [x for x in colors if any(x in res.types(r.key, "thief") for _, r in sweep.points)]
    est = {(x, i): res.est(r.key, t, "thief", x, "banked")
           for i, (_, r) in enumerate(sweep.points) for x in types}
    ok = {k: e for k, e in est.items() if e.n}
    ticks = _ticks(max(e.hi if e.n > 1 else e.mean for e in ok.values()))
    band = (W - ML - MR) / len(sweep.points)

    def y(v):
        return MT + (H - MT - MB) * (1 - max(0.0, v) / ticks[-1])

    def x(typ, i):      # seriler hafif kaydırılır: hata çubukları üst üste binmesin
        return ML + band * (i + .5) + (types.index(typ) - (len(types) - 1) / 2) * 12

    s = [f'<svg viewBox="0 0 {W} {H}" role="group" aria-label="{esc(sweep.title)}: kişi başına '
         f'güvene alınan para, {minutes(t)}">']
    for v in ticks:
        s.append(f'<line x1="{ML}" x2="{W - MR}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
                 f'stroke="var(--{"axis" if v == 0 else "grid"})"/>'
                 f'<text x="{ML - 8}" y="{y(v) + 4:.1f}" text-anchor="end">'
                 f'{num(v / 1000, 0 if v % 1000 == 0 else 1) + " bin" if v else "0"}</text>')
    for typ in types:
        c = f"var(--s{colors[typ]})"
        pts = [(i, ok[typ, i]) for i in range(len(sweep.points)) if (typ, i) in ok]
        if sweep.ordered:
            s.append('<polyline fill="none" stroke-width="2" stroke-linejoin="round" '
                     f'stroke="{c}" points="'
                     + " ".join(f"{x(typ, i):.1f},{y(e.mean):.1f}" for i, e in pts) + '"/>')
        for i, e in pts:
            if e.n > 1:
                s.append(f'<line x1="{x(typ, i):.1f}" x2="{x(typ, i):.1f}" y1="{y(e.lo):.1f}" '
                         f'y2="{y(e.hi):.1f}" stroke="{c}" stroke-width="1.5"/>')
            s.append(f'<circle cx="{x(typ, i):.1f}" cy="{y(e.mean):.1f}" r="5" fill="{c}" '
                     'stroke="var(--surface)" stroke-width="2"/>')
    for i, (label, r) in enumerate(sweep.points):
        tip = {"title": f"{r.thief_label}" if sweep.ordered else label,
               "rows": [[colors[x_], x_, money(ok[x_, i].mean)
                         + (f" ± {money(ok[x_, i].half)}" if ok[x_, i].n > 1 else "")]
                        for x_ in types if (x_, i) in ok]}
        desc = tip["title"] + ": " + ", ".join(f"{a} {b}" for _, a, b in tip["rows"])
        s.append(f'<text x="{ML + band * (i + .5):.1f}" y="{H - MB + 20}" text-anchor="middle">'
                 f'{esc(label)}</text>'
                 f'<rect class="hit" tabindex="0" role="img" aria-label="{esc(desc)}" '
                 f'x="{ML + band * i:.1f}" y="{MT}" width="{band:.1f}" height="{H - MT - MB}" '
                 f'data-tip="{esc(json.dumps(tip, ensure_ascii=False))}"/>')
    s.append(f'<text x="{ML + (W - ML - MR) / 2}" y="{H - 6}" text-anchor="middle">'
             f'{esc(sweep.title)}</text></svg>')
    legend = "".join(f'<span><i class="key" style="background:var(--s{colors[x_]})"></i>'
                     f'{esc(x_)}</span>' for x_ in types)
    return f'<div class="legend">{legend}</div>' + "".join(s)


def leader_text(res: Results, roster: str, t: int) -> str:
    lead = res.leaders(roster, t)
    return lead[0] if len(lead) == 1 else "belirsiz: " + " / ".join(lead)


def _winners(res: Results, sweep: Sweep, times: list[int]) -> str:
    rows = []
    for label, r in sweep.points:
        name = r.thief_label if sweep.ordered else label
        cells = [f"<b>{esc(x)}</b>" if ":" not in x else f'<span class="pm">{esc(x)}</span>'
                 for x in (leader_text(res, r.key, t) for t in times)]
        rows.append((False, [esc(name), *cells]))
    return table(["Kadro", *map(minutes, times)], rows, left=1 + len(times))


def _thief_tables(res: Results, sweep: Sweep, t: int) -> str:
    money_rows, fight_rows, legend_rows = [], [], []
    for label, r in sweep.points:
        name = r.thief_label if sweep.ordered else label
        for i, typ in enumerate(res.types(r.key, "thief")):
            first = [esc(name) if i == 0 else "", esc(typ)]

            def e(metric, fmt=num):
                return pm(res.est(r.key, t, "thief", typ, metric), fmt)

            def tot(metric):
                return res.total(r.key, t, "thief", typ, metric)
            share, med = res.level2(r.key, t, "thief", typ)
            money_rows.append((i == 0, first + [
                e("banked", money), e("level", lambda v: num(v, 2)),
                pm(share, lambda v: f"%{v * 100:.0f}"), f"{med:.0f}. sn" if med else "—",
                e("robberies"), e("aborted"), e("vaults", lambda v: num(v, 2)), e("switches")]))
            fight_rows.append((i == 0, first + [e("arrested"), e("deaths"), e("kills"),
                                                e("ambushes"), e("police_beaten")]))
            legend_rows.append((i == 0, first + [rate(tot("bank_wins"), tot("bank_tries")),
                                                 rate(tot("gallery_wins"), tot("gallery_tries"))]))
    return ("<h3>Para, level ve soygun (kişi başına)</h3><div class=card>" + table(
        ["Kadro", "Kişilik", "Güvene alınan", "Level", "Level 2'ye ulaşan", "Ortanca L2 süresi",
         "Soygun", "Yarıda kalan", "Kasa", "Fikir değiştirme"], money_rows, 2)
        + "</div><h3>Çatışma ve kayıplar (kişi başına)</h3><div class=card>" + table(
        ["Kadro", "Kişilik", "Tutuklandı", "Öldü", "Öldürdü", "Pusu", "Polis yendi"], fight_rows, 2)
        + "</div><h3>Banka ve galeri (bütün maçların toplamı: başarılı/deneme)</h3><div class=card>"
        + table(["Kadro", "Kişilik", "Merkez bankası", "Sanat galerisi"], legend_rows, 2) + "</div>")


def _police_table(res: Results, sweep: Sweep, t: int) -> str:
    rows = []
    for label, r in sweep.points:
        name = r.thief_label if sweep.ordered else label
        for i, typ in enumerate(res.types(r.key, "police")):
            def e(metric, fmt=num):
                return pm(res.est(r.key, t, "police", typ, metric), fmt)
            rows.append((i == 0, [esc(name) if i == 0 else "", esc(typ), e("arrests"),
                                  e("income", money), e("defeated"),
                                  e("level", lambda v: num(v, 2))]))
    return "<h3>Polisler (kişi başına)</h3><div class=card>" + table(
        ["Kadro", "Polis", "Tutuklama", "Kazanç", "Yenildi", "Level"], rows, 2) + "</div>"


def render(res: Results, sweeps: list[Sweep], times: list[int], thief_types: list[str],
           info: str) -> str:
    colors = {t: i for i, t in enumerate(thief_types)}
    if len(colors) > 3:
        raise ValueError("grafik paleti en fazla 3 hırsız kişiliği için doğrulandı")
    last = times[-1]
    out = ['<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           f"<title>Denge testi raporu</title><style>{CSS}</style></head><body><main>"
           f'<h1>Denge testi raporu</h1><p class="sub">{esc(info)}</p>'
           "<p>± değerleri %95 güven aralığıdır ve maçlar arasından hesaplanır. Bir kişilik, aynı "
           "maçlarda diğerlerinin hepsinden belirgin şekilde fazla para kazandıysa kazanan sayılır; "
           "değilse sonuç “belirsiz” yazılır.</p>"]
    for sw in sweeps:
        out.append(f"<h2>{esc(sw.title)}: kim kazandı?</h2><div class=card>"
                   f"{_winners(res, sw, times)}</div>")
    out.append('<div class="filter" role="group" aria-label="Maç süresi"><span class="sub">'
               "Ayrıntılar, maçın</span>"
               + "".join(f'<button data-t="{t}" aria-pressed="{str(t == last).lower()}">'
                         f"{minutes(t)}</button>" for t in times)
               + '<span class="sub">ölçümü</span></div>')
    for t in times:
        out.append(f'<div data-at="{t}"{"" if t == last else " hidden"}>')
        for sw in sweeps:
            out.append(f"<h2>{esc(sw.title)}</h2><h3>Kişi başına güvene alınan para, "
                       f"{minutes(t)}</h3><div class=card>{chart(res, sw, t, colors)}</div>"
                       + _thief_tables(res, sw, t) + _police_table(res, sw, t))
        out.append("</div>")
    out.append(f'</main><div id="tip" role="status"></div><script>{JS}</script></body></html>')
    return "".join(out)
