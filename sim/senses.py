"""Duyular: görme ve duyma (pygame yok).

- Görme (sight): karşıdakinin polis, hırsız ya da sivil olduğunu söyler. Henüz
  soygun yapmamış (sivil) hırsız sivil görünür.
- Duyma (hearing): sadece birinin (hareket eden birinin) orada olduğunu söyler, kim
  olduğunu değil. Ses herkes için aynıdır.
- Ganimet hiçbir zaman görünmez.
- Pusuda (hareketsiz, gizli) bekleyen sadece ambush.conceal_dist içinden görülür.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .agent import MOVING, POLICE

if TYPE_CHECKING:
    from .agent import Agent
    from .world import World

SEEN_POLICE, SEEN_THIEF, SEEN_CIVILIAN, HEARD = "police", "thief", "civilian", "unknown"


@dataclass(frozen=True)
class Percept:
    other: int
    kind: str           # police | thief | civilian | unknown
    x: float
    y: float
    dist: float


def perceive(world: "World", agent: "Agent", sight: float, hearing: float) -> list[Percept]:
    conceal = world.combat.cfg["ambush"]["conceal_dist"]
    out = []
    for o in world.agents:
        if o is agent or not o.visible:
            continue
        d = math.hypot(o.x - agent.x, o.y - agent.y)
        if o.concealed and d > conceal:
            continue                    # pusuda gizli: görülmez, duyulmaz
        if d <= sight:
            if o.team == POLICE:
                kind = SEEN_POLICE
            else:
                kind = SEEN_CIVILIAN if o.civilian else SEEN_THIEF
            out.append(Percept(o.id, kind, o.x, o.y, d))
        elif d <= hearing and o.state == MOVING:
            out.append(Percept(o.id, HEARD, o.x, o.y, d))
    return out
