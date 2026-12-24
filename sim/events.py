"""Eventler: elle ya da rastgele tetiklenen olaylar (pygame yok).

- bridge_closed:  bir köprü (varsayılan Üst köprü) bir süre kapanır, trafik başka yola yığılır.
- shift_change:   vardiya değişimi, birkaç polis bir süre haritadan çekilir.
- legendary_drop: haritada rastgele bir kavşağa legendary key düşer, ilk ulaşan hırsız alır.

Rastgele zamanlama kendi RNG'siyle üretilir; aynı seed her maçta aynı event takvimini verir.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .agent import IDLE, OFF_DUTY, POLICE, THIEF
from .inventory import LEGENDARY, Key

if TYPE_CHECKING:
    from .world import World

EVENT_NAMES = {"bridge_closed": "Köprü kapandı", "shift_change": "Vardiya değişimi",
               "legendary_drop": "Legendary key düştü"}


@dataclass
class GroundKey:
    node: int
    x: float
    y: float
    key: Key
    dropped_at: float


class Events:
    def __init__(self, world: "World", cfg: dict):
        self.world = world
        self.cfg = cfg
        self.rng = random.Random(world.seed * 104729 + 17)   # ayrı RNG: maçın geri kalanını bozmaz
        self.ground_keys: list[GroundKey] = []
        self.timers: list[tuple[float, str, object]] = []   # (bitiş zamanı, tür, veri)
        self.history: list[tuple[float, str, str]] = []     # (zaman, tür, kaynak: elle/rastgele)
        self.random_enabled = bool(cfg["random"]["enabled"])
        self.next_random = self._draw_next(0.0)

    # --- zamanlama --------------------------------------------------------
    def _draw_next(self, now: float) -> float:
        lo, hi = self.cfg["random"]["interval_sec"]
        return now + self.rng.uniform(lo, hi)

    def active(self, kind: str) -> bool:
        return any(k == kind for _, k, _ in self.timers)

    def remaining(self, kind: str) -> float:
        left = [end - self.world.time for end, k, _ in self.timers if k == kind]
        return max(left) if left else 0.0

    # --- tetikleme --------------------------------------------------------
    def trigger(self, kind: str, source: str = "elle") -> bool:
        ok = {"bridge_closed": self._bridge_closed, "shift_change": self._shift_change,
              "legendary_drop": self._legendary_drop}[kind]()
        if ok:
            self.history.append((self.world.time, kind, source))
        return ok

    def _bridge_closed(self) -> bool:
        w, c = self.world, self.cfg["bridge_closed"]
        idx = next((i for i, b in enumerate(w.graph.bridges) if b.name == c["bridge"]), None)
        if idx is None or w.graph.bridges[idx].closed:
            return False
        w.graph.set_bridge_closed(idx, True)
        w.replan_all()
        self.timers.append((w.time + c["duration_sec"], "bridge_closed", idx))
        w.log("event", f"EVENT: {c['bridge']} {c['duration_sec']:.0f} sn kapandı, trafik başka "
                       f"yola yığılacak", broadcast=True)
        return True

    def _shift_change(self) -> bool:
        w, c = self.world, self.cfg["shift_change"]
        on_duty = [p for p in w.agents if p.team == POLICE and p.visible]
        if not on_duty:
            return False
        leaving = self.rng.sample(on_duty, min(c["police_count"], len(on_duty)))
        karakol = w.graph.venue_by_name["Karakol"].node
        for p in leaving:
            p.place_at(w.graph, karakol)
            p.state = OFF_DUTY
            p.wait = c["duration_sec"]
            p.memory.pop("plan", None)
        names = ", ".join(p.name for p in leaving)
        w.log("event", f"EVENT: vardiya değişimi, {names} {c['duration_sec']:.0f} sn görevde değil",
              broadcast=True)
        return True

    def _legendary_drop(self) -> bool:
        w, c = self.world, self.cfg["legendary_drop"]
        nodes = [n for n in w.graph.nodes.values() if n.kind in c["node_kinds"]]
        n = self.rng.choice(nodes)
        self.ground_keys.append(GroundKey(n.id, n.x, n.y, Key(LEGENDARY), w.time))
        w.log("event", f"EVENT: haritaya legendary key düştü (düğüm {n.id}), ilk ulaşan alır!",
              broadcast=True)
        return True

    # --- adım -------------------------------------------------------------
    def tick(self, dt: float) -> None:
        w = self.world
        now = w.time
        # biten eventler
        for end, kind, data in list(self.timers):
            if now >= end:
                self.timers.remove((end, kind, data))
                if kind == "bridge_closed" and w.graph.bridges[data].closed:
                    w.graph.set_bridge_closed(data, False)
                    w.replan_all()
                    w.log("event", f"EVENT bitti: {w.graph.bridges[data].name} yeniden açıldı",
                          broadcast=True)
        # yerdeki anahtarlar: yakınındaki ilk hırsız alır
        c = self.cfg["legendary_drop"]
        for gk in list(self.ground_keys):
            if now - gk.dropped_at > c["expire_sec"]:
                self.ground_keys.remove(gk)
                w.log("event", "EVENT bitti: yerdeki legendary key kayboldu", broadcast=True)
                continue
            takers = [a for a in w.agents if a.team == THIEF and a.visible
                      and math.hypot(a.x - gk.x, a.y - gk.y) <= c["pickup_dist"]]
            if takers:
                a = min(takers, key=lambda t: (math.hypot(t.x - gk.x, t.y - gk.y), t.id))
                a.inv.keys.append(gk.key)
                a.inv.keys_found += 1
                self.ground_keys.remove(gk)
                w.log("event", f"{a.name} yerdeki legendary key'i aldı!", a, broadcast=True)
                w.note(a, "Yerden legendary key aldı")
        # rastgele eventler
        if self.random_enabled and now >= self.next_random:
            weights = self.cfg["random"]["weights"]
            kinds = sorted(weights)
            kind = self.rng.choices(kinds, [weights[k] for k in kinds])[0]
            self.trigger(kind, "rastgele")
            self.next_random = self._draw_next(now)
