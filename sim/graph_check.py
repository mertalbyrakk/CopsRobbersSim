"""city_graph.json tutarlılık kontrolü ve onarımı (pygame kullanmaz).

Bilinen hata türü: bir yol ortasına bağlantı noktası eklenip ikiye bölünürken
parçaların uç noktaları / uzunlukları / çizgileri yer değiştirmiş. Kenarın
çizgisi (points) doğru kabul edilir; uç noktalar çizginin başına ve sonuna en
yakın noktalara yeniden atanır.
"""
from __future__ import annotations

import copy
import math


def _polyline_len(points) -> float:
    return sum(math.dist(points[i], points[i + 1]) for i in range(len(points) - 1))


def _nearest_node(nodes, p, exclude=()):
    best, best_d = None, float("inf")
    for n in nodes:
        if n["id"] in exclude:
            continue
        d = math.dist(p, (n["x"], n["y"]))
        if d < best_d:
            best, best_d = n["id"], d
    return best, best_d


def check_and_repair(data: dict, tol: float = 6.0):
    """Veriyi kontrol eder. (onarılmış_kopya, sorun_listesi) döner.

    sorun_listesi boşsa veri zaten tutarlıdır.
    """
    data = copy.deepcopy(data)
    nodes = data["nodes"]
    by_id = {n["id"]: n for n in nodes}
    issues: list[str] = []

    for e in data["edges"]:
        a, b, pts = by_id[e["a"]], by_id[e["b"]], e["points"]
        pa, pb = (a["x"], a["y"]), (b["x"], b["y"])
        p0, p1 = pts[0], pts[-1]
        forward = math.dist(p0, pa) <= tol and math.dist(p1, pb) <= tol
        backward = math.dist(p0, pb) <= tol and math.dist(p1, pa) <= tol
        if forward:
            continue
        if backward:
            e["points"] = list(reversed(pts))
            issues.append(f"{e['a']}-{e['b']}: çizgi ters yönde yazılmış, çevrildi")
            continue

        old = f"{e['a']}-{e['b']} (uzunluk {e['length']})"
        na, da = _nearest_node(nodes, p0)
        nb, db = _nearest_node(nodes, p1)
        if na == nb:
            # Dejenere parça: çizgi tek noktaya çökmüş. Bu noktayı en yakın
            # komşu noktaya bağlayan kısa kenar olarak yorumla.
            nb, db = _nearest_node(nodes, p0, exclude={na})
            q = (by_id[nb]["x"], by_id[nb]["y"])
            e["points"] = [[by_id[na]["x"], by_id[na]["y"]], [q[0], q[1]]]
        if max(da, db) > tol and na != nb:
            issues.append(f"{old}: çizgi uçları hiçbir noktaya oturmuyor (atlandı)")
            continue
        e["a"], e["b"] = na, nb
        e["length"] = round(max(_polyline_len(e["points"]),
                                math.dist((by_id[na]["x"], by_id[na]["y"]),
                                          (by_id[nb]["x"], by_id[nb]["y"]))), 1)
        issues.append(f"{old} -> {na}-{nb} (uzunluk {e['length']})")

    seen = set()
    for e in data["edges"]:
        key = frozenset((e["a"], e["b"]))
        if key in seen:
            issues.append(f"{e['a']}-{e['b']}: aynı iki nokta arasında birden fazla kenar")
        seen.add(key)
        if e["a"] == e["b"]:
            issues.append(f"{e['a']}: kendine bağlı kenar")

    return data, issues
