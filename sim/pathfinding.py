"""Graf üzerinde A*. Maliyet = kenar uzunluğu, sezgisel = düz mesafe."""
from __future__ import annotations

import heapq
import math

from .graph import CityGraph


def astar(graph: CityGraph, start: int, goal: int,
          allow_through_venues: bool = False) -> list[int] | None:
    """start'tan goal'a en kısa düğüm listesini döner; yol yoksa None.

    Kapalı kenarlar (graph.closed_edges) kullanılmaz. allow_through_venues
    False ise mekan düğümleri sadece başlangıç/hedef olabilir, içinden geçilmez.
    """
    if start == goal:
        return [start]
    gx, gy = graph.pos(goal)

    def h(n: int) -> float:
        x, y = graph.pos(n)
        return math.hypot(x - gx, y - gy)

    g = {start: 0.0}
    came: dict[int, int] = {}
    open_heap = [(h(start), 0.0, start)]
    closed: set[int] = set()
    while open_heap:
        _, cost, cur = heapq.heappop(open_heap)
        if cur == goal:
            path = [cur]
            while cur in came:
                cur = came[cur]
                path.append(cur)
            return path[::-1]
        if cur in closed:
            continue
        closed.add(cur)
        if (not allow_through_venues and cur != start
                and graph.nodes[cur].kind == "mekan"):
            continue
        for nb, eid in graph.adj[cur]:
            if eid in graph.closed_edges or nb in closed:
                continue
            nc = cost + graph.edges[eid].length
            if nc < g.get(nb, math.inf):
                g[nb] = nc
                came[nb] = cur
                heapq.heappush(open_heap, (nc + h(nb), nc, nb))
    return None


def path_length(graph: CityGraph, path: list[int]) -> float:
    return sum(graph.edge_between(path[i], path[i + 1]).length for i in range(len(path) - 1))


class DistanceCache:
    """Düğümler arası en kısa yol mesafeleri (kaynak başına tembel Dijkstra).

    Köprü durumu değişince (graph.closed_version) kendini otomatik sıfırlar.
    Yapay zeka her düşünmede onlarca hedefi karşılaştırdığı için A*'ı tekrar
    tekrar çağırmak yerine bu tablo kullanılır.
    """

    def __init__(self, graph: CityGraph, allow_through_venues: bool = False):
        self.graph = graph
        self.allow_through_venues = allow_through_venues
        self._key = graph.closed_version
        self._rows: dict[int, dict[int, float]] = {}

    def _check(self) -> None:
        key = self.graph.closed_version
        if key != self._key:
            self._key = key
            self._rows.clear()

    def row(self, source: int) -> dict[int, float]:
        self._check()
        r = self._rows.get(source)
        if r is None:
            r = self._dijkstra(source)
            self._rows[source] = r
        return r

    def get(self, a: int, b: int) -> float:
        return self.row(a).get(b, math.inf)

    def _dijkstra(self, s: int) -> dict[int, float]:
        g = self.graph
        dist = {s: 0.0}
        pq = [(0.0, s)]
        done: set[int] = set()
        while pq:
            d, u = heapq.heappop(pq)
            if u in done:
                continue
            done.add(u)
            if not self.allow_through_venues and u != s and g.nodes[u].kind == "mekan":
                continue
            for v, eid in g.adj[u]:
                if eid in g.closed_edges:
                    continue
                nd = d + g.edges[eid].length
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
        return dist
