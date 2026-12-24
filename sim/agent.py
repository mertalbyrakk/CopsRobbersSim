"""Karakter: graf üzerinde kenar çizgileri boyunca akıcı hareket (pygame yok)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .graph import CityGraph, Edge
from .inventory import Inventory

THIEF = "thief"
POLICE = "police"

# Durumlar
IDLE, MOVING, WAITING, ACTING, OUT = "idle", "moving", "waiting", "acting", "out"
JAILED = "jailed"   # hırsız: karakolda hapiste
DOWN = "down"       # polis: çatışmayı kaybetti, karakola dönüyor
OFF_DUTY = "off_duty"   # polis: vardiya değişimi eventi, bir süre görevde değil
OFF_MAP_STATES = (OUT, JAILED, DOWN, OFF_DUTY)


@dataclass
class Agent:
    id: int
    team: str                   # THIEF | POLICE
    name: str
    speed: float                # birim / saniye
    node: int                   # son geçilen (ya da üzerinde durulan) düğüm
    x: float = 0.0
    y: float = 0.0

    edge: Edge | None = None    # şu an üzerinde yürünen kenar (node -> edge.other(node))
    s: float = 0.0              # kenar boyunca katedilen mesafe
    route: list[int] = field(default_factory=list)  # kenarın ucundan sonraki düğümler
    goal: int | None = None     # hedef düğüm
    intent: str | None = None   # hedefe varınca ne yapılacak (rob, vault, sell, exit, wander)
    wait: float = 0.0           # bekleme / harita dışı kalan süre
    state: str = IDLE           # idle | moving | waiting | acting | out

    activity: Any = None        # robbery.Activity
    inv: Inventory = field(default_factory=Inventory)
    civilian: bool = True       # ilk soyguna kadar sivil
    memory: dict = field(default_factory=dict)   # kontrolcünün kendi notları
    personality: Any = None     # ThiefPersonality (hırsızlar)

    # çatışma
    hp: float = 100.0
    level: int = 1
    weapon_level: int = 1       # 1 = temel silah
    armor_level: int = 0        # 0 = zırh yok
    car_level: int = 1          # 1 = temel araba (hızı araba belirler, ölünce gitmez)
    last_hit: float = -1e9      # son hasar aldığı zaman
    combat_until: float = -1e9  # bu zamana kadar çatışmada sayılır
    dmg_from: dict = field(default_factory=dict)  # saldıran id -> bu çatışmada verdiği hasar
    concealed: bool = False     # pusuda gizli bekliyor (sadece çok yakından görülür)
    ambush_until: float = -1e9  # pusu güç bonusunun bittiği zaman

    distance_travelled: float = 0.0
    arrivals: int = 0

    @property
    def visible(self) -> bool:
        """Haritada mı (görülebilir, çatışabilir)?"""
        return self.state not in OFF_MAP_STATES

    def in_combat(self, now: float) -> bool:
        return now < self.combat_until

    def place_at(self, graph: CityGraph, node: int) -> None:
        """Ajanı bir düğüme ışınlar (hapis, yeniden doğma)."""
        self.concealed = False
        self.node = node
        self.edge, self.route, self.s = None, [], 0.0
        self.goal = self.intent = None
        self.update_position(graph)

    def start_activity(self, act) -> None:
        self.concealed = False
        self.activity = act
        self.state = ACTING
        self.goal = None
        self.intent = None

    def go_out(self, seconds: float) -> None:
        self.concealed = False
        self.state = OUT
        self.wait = seconds
        self.edge = None
        self.route = []
        self.goal = None
        self.intent = None

    def wait_for(self, seconds: float) -> None:
        self.state = WAITING
        self.wait = seconds
        self.goal = None
        self.intent = None

    @property
    def next_node(self) -> int | None:
        return self.edge.other(self.node) if self.edge else None

    def set_path(self, graph: CityGraph, path: list[int]) -> None:
        """path[0] ajanın bulunduğu düğüm (ya da yürüdüğü kenarın ucu) olmalı."""
        self.concealed = False          # hareket eden gizlenemez
        if self.edge is not None:
            # Kenar ortasındayız: kenarın ucuna kadar devam, sonrası yeni rota
            assert path[0] == self.next_node, "rota kenar ucundan başlamalı"
            self.route = path[1:]
        else:
            assert path[0] == self.node
            self.route = path[1:]
            self._enter_next_edge(graph)
        self.goal = path[-1]
        self.state = MOVING if (self.edge or self.route) else IDLE

    def _enter_next_edge(self, graph: CityGraph) -> None:
        if not self.route:
            self.edge = None
            return
        nxt = self.route.pop(0)
        self.edge = graph.edge_between(self.node, nxt)
        self.s = 0.0

    def step(self, graph: CityGraph, dt: float) -> bool:
        """dt saniye ilerler. Hedefe bu adımda varıldıysa True döner."""
        if self.edge is None:
            return False
        remaining = self.speed * dt
        arrived = False
        while remaining > 0 and self.edge is not None:
            left = self.edge.geom_length - self.s
            if remaining < left:
                self.s += remaining
                self.distance_travelled += remaining
                remaining = 0
            else:
                self.distance_travelled += left
                remaining -= left
                self.node = self.edge.other(self.node)
                self.edge = None
                self.s = 0.0
                if self.route:
                    self._enter_next_edge(graph)
                else:
                    arrived = True
        self.update_position(graph)
        return arrived

    def update_position(self, graph: CityGraph) -> None:
        if self.edge is None:
            self.x, self.y = graph.pos(self.node)
        else:
            self.x, self.y = self.edge.point_at(self.s, self.node)

    def remaining_polyline(self, graph: CityGraph) -> list[tuple[float, float]]:
        """Çizim için: şu anki konumdan hedefe kadar olan çizgi."""
        pts = [(self.x, self.y)]
        if self.edge is None:
            return pts
        cur = self.edge.other(self.node)
        ep = self.edge.oriented_points(self.node)
        # Kenarın kalan kısmı: s'den sonraki çizgi noktaları
        acc = 0.0
        for i in range(len(ep) - 1):
            seg = ((ep[i + 1][0] - ep[i][0]) ** 2 + (ep[i + 1][1] - ep[i][1]) ** 2) ** 0.5
            acc += seg
            if acc > self.s:
                pts.append(ep[i + 1])
        for nxt in self.route:
            e = graph.edge_between(cur, nxt)
            pts.extend(e.oriented_points(cur)[1:])
            cur = nxt
        return pts
