"""Şehir yol ağı. Koordinatlar city_graph.json'un piksel uzayındadır (pygame yok)."""
from __future__ import annotations

import json
import math
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from .graph_check import check_and_repair


@dataclass
class Node:
    id: int
    x: float
    y: float
    kind: str           # kavsak | uc | cikis | baglanti | mekan
    ada: str | None
    venue: str | None = None


@dataclass
class Edge:
    id: int
    a: int
    b: int
    length: float       # A* maliyeti
    kopru: bool
    giris: bool
    points: list[tuple[float, float]]   # a -> b yönünde çizgi
    cum: list[float] = field(default_factory=list)  # çizgi boyunca birikimli mesafe

    def __post_init__(self):
        self.cum = [0.0]
        for i in range(len(self.points) - 1):
            self.cum.append(self.cum[-1] + math.dist(self.points[i], self.points[i + 1]))

    @property
    def geom_length(self) -> float:
        return self.cum[-1]

    def other(self, node_id: int) -> int:
        return self.b if node_id == self.a else self.a

    def point_at(self, s: float, from_node: int) -> tuple[float, float]:
        """from_node'dan itibaren çizgi boyunca s mesafedeki nokta."""
        total = self.cum[-1]
        if total <= 0:
            p = self.points[0]
            return (p[0], p[1])
        if from_node != self.a:
            s = total - s
        s = min(max(s, 0.0), total)
        # ikili arama yerine doğrusal tarama: çizgiler kısa (<15 nokta)
        for i in range(len(self.cum) - 1):
            if s <= self.cum[i + 1]:
                seg = self.cum[i + 1] - self.cum[i]
                t = 0.0 if seg <= 0 else (s - self.cum[i]) / seg
                (x0, y0), (x1, y1) = self.points[i], self.points[i + 1]
                return (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        p = self.points[-1]
        return (p[0], p[1])

    def oriented_points(self, from_node: int) -> list[tuple[float, float]]:
        return list(self.points) if from_node == self.a else list(reversed(self.points))


@dataclass
class Venue:
    name: str
    tur: str            # soygun | satis | karakol | legendary
    ada: str | None
    node: int
    connections: list[int]

    @property
    def entrance_count(self) -> int:
        return len(self.connections)


@dataclass
class BridgeGroup:
    key: str            # "15-22" gibi, grubun iki uç noktası
    name: str
    edge_ids: list[int]
    closed: bool = False


class CityGraph:
    def __init__(self, data: dict, bridge_names: dict[str, str] | None = None):
        data, issues = check_and_repair(data)
        if issues:
            warnings.warn(
                "city_graph.json tutarsız, bellekte onarıldı "
                f"({len(issues)} sorun). Kalıcı düzeltme: python tools/validate_graph.py --fix"
            )

        self.nodes: dict[int, Node] = {}
        for n in data["nodes"]:
            self.nodes[n["id"]] = Node(n["id"], float(n["x"]), float(n["y"]), n["kind"],
                                       n.get("ada"), n.get("mekan"))

        self.edges: list[Edge] = []
        self.adj: dict[int, list[tuple[int, int]]] = {nid: [] for nid in self.nodes}
        for i, e in enumerate(data["edges"]):
            a, b = self.nodes[e["a"]], self.nodes[e["b"]]
            pts = [tuple(map(float, p)) for p in e["points"]]
            # Çizgi uçlarını tam olarak nokta koordinatlarına oturt
            pts[0], pts[-1] = (a.x, a.y), (b.x, b.y)
            edge = Edge(i, a.id, b.id, float(e["length"]), bool(e.get("kopru")),
                        bool(e.get("giris")), pts)
            # Dosyadaki uzunluklar yuvarlanmış noktalardan hesaplanmış; düz mesafenin
            # altına düşmesin ki A* sezgiseli (düz mesafe) geçerli kalsın.
            edge.length = max(edge.length, edge.geom_length)
            self.edges.append(edge)
            self.adj[a.id].append((b.id, i))
            self.adj[b.id].append((a.id, i))

        self.venues: list[Venue] = [
            Venue(m["ad"], m["tur"], m.get("ada"), m["node"], list(m["yol_baglantilari"]))
            for m in data["mekanlar"]
        ]
        self.venue_by_node = {v.node: v for v in self.venues}
        self.venue_by_name = {v.name: v for v in self.venues}

        self.bridges = self._build_bridge_groups(bridge_names or {})
        self.closed_edges: set[int] = set()
        self.closed_version = 0     # köprü durumu her değiştiğinde artar (mesafe önbelleği için)

    @classmethod
    def load(cls, path: str | Path, bridge_names: dict[str, str] | None = None) -> "CityGraph":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), bridge_names)

    # --- köprüler -------------------------------------------------------
    def _build_bridge_groups(self, names: dict[str, str]) -> list[BridgeGroup]:
        """Birbirine bağlı köprü kenarlarını tek köprü olarak gruplar."""
        bridge_edges = [e for e in self.edges if e.kopru]
        unvisited = {e.id for e in bridge_edges}
        groups = []
        while unvisited:
            start = unvisited.pop()
            comp, stack = {start}, [start]
            while stack:
                cur = self.edges[stack.pop()]
                for other in list(unvisited):
                    o = self.edges[other]
                    # Ara düğüm sadece köprü kenarlarına (ve mekan girişine) bağlıysa aynı köprü
                    shared = {cur.a, cur.b} & {o.a, o.b}
                    if shared and all(self.nodes[s].kind == "baglanti" for s in shared):
                        unvisited.discard(other)
                        comp.add(other)
                        stack.append(other)
            deg: dict[int, int] = {}
            for eid in comp:
                for n in (self.edges[eid].a, self.edges[eid].b):
                    deg[n] = deg.get(n, 0) + 1
            ends = sorted(n for n, d in deg.items() if d == 1) or sorted(deg)
            key = f"{ends[0]}-{ends[-1]}"
            groups.append(BridgeGroup(key, names.get(key, f"Köprü {key}"), sorted(comp)))
        # sabit sıra: üst köprü önce gelsin diye y'ye göre, sonra x'e göre
        def sort_key(g):
            e = self.edges[g.edge_ids[0]]
            return (min(self.nodes[e.a].y, self.nodes[e.b].y), self.nodes[e.a].x)
        groups.sort(key=sort_key)
        return groups

    def set_bridge_closed(self, index: int, closed: bool) -> None:
        g = self.bridges[index]
        g.closed = closed
        self.closed_version += 1
        for eid in g.edge_ids:
            if closed:
                self.closed_edges.add(eid)
            else:
                self.closed_edges.discard(eid)

    def toggle_bridge(self, index: int) -> bool:
        self.set_bridge_closed(index, not self.bridges[index].closed)
        return self.bridges[index].closed

    def toggle_all_bridges(self) -> bool:
        close = not all(g.closed for g in self.bridges)
        for i in range(len(self.bridges)):
            self.set_bridge_closed(i, close)
        return close

    def is_open(self, edge_id: int) -> bool:
        return edge_id not in self.closed_edges

    # --- yardımcılar ----------------------------------------------------
    def pos(self, node_id: int) -> tuple[float, float]:
        n = self.nodes[node_id]
        return (n.x, n.y)

    def edge_between(self, a: int, b: int) -> Edge:
        for nb, eid in self.adj[a]:
            if nb == b:
                return self.edges[eid]
        raise KeyError(f"{a}-{b} arasında kenar yok")
