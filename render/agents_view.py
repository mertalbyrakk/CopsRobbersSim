"""Karakterlerin (ikonlarla) ve seçili karakterin rotasının çizimi.

Her karakter takım içindeki sırasına göre bir renk alır ve assets/icons içindeki
hirsiz_<renk>.png / polis_<renk>.png ikonuyla çizilir. Rota, ikonun halka rengindedir;
bu renk ikon dosyasından otomatik okunur. Renk ataması sadece çizime aittir,
simülasyon çekirdeği renkleri bilmez.
"""
from __future__ import annotations

import math
import warnings
from collections import Counter
from pathlib import Path

import pygame

from sim.agent import POLICE, THIEF, Agent
from sim.config import resolve
from sim.world import World

from .camera import Camera

TEAM_PREFIX = {THIEF: "hirsiz", POLICE: "polis"}


def ring_color(icon: pygame.Surface) -> tuple[int, int, int]:
    """İkonun dış halkasındaki en sık opak rengi bulur."""
    w, h = icon.get_size()
    cx, cy = (w - 1) / 2, (h - 1) / 2
    r_out = min(w, h) / 2
    counts: Counter = Counter()
    for y in range(h):
        for x in range(w):
            d = math.hypot(x - cx, y - cy)
            if r_out * 0.82 < d < r_out * 0.96:
                c = icon.get_at((x, y))
                if c.a > 200:
                    counts[(c.r, c.g, c.b)] += 1
    if not counts:
        return (255, 255, 255)
    return counts.most_common(1)[0][0]


class AgentsView:
    def __init__(self, cfg: dict):
        c = cfg["colors"]
        self.col_outline = tuple(c["agent_outline"])
        self.col_sel = tuple(c["selected"])
        self.col_loot = tuple(c["loot"])
        s = cfg["sizes"]
        self.pick_radius = s["pick_radius_px"]
        self.route_width = s["route_width"]

        ic = cfg["icons"]
        self.icon_dir = Path(resolve(ic["dir"]))
        self.team_colors = {THIEF: ic["thief_colors"], POLICE: ic["police_colors"]}
        self.size_world = ic["size_world"]
        self.min_px, self.max_px = ic["min_px"], ic["max_px"]
        self.civilian_alpha = ic["civilian_alpha"]

        self._icons: dict[str, pygame.Surface] = {}       # dosya adı -> orijinal ikon
        self._ring: dict[str, tuple[int, int, int]] = {}  # dosya adı -> halka rengi
        self._scaled: dict[tuple, pygame.Surface] = {}    # (dosya, boyut, sivil) -> ölçeklenmiş
        self._assigned: dict[int, str] = {}               # ajan id -> dosya adı

    # --- ikon ataması -----------------------------------------------------
    def _load(self, name: str) -> None:
        img = pygame.image.load(str(self.icon_dir / f"{name}.png")).convert_alpha()
        self._icons[name] = img
        self._ring[name] = ring_color(img)

    def icon_name(self, world: World, a: Agent) -> str:
        name = self._assigned.get(a.id)
        if name is None:
            team = [o for o in world.agents if o.team == a.team]
            idx = team.index(a)
            colors = self.team_colors[a.team]
            if idx >= len(colors) and idx == len(colors):
                warnings.warn(f"{a.team} için {len(colors)} ikon rengi var, fazlası başa dönecek")
            name = f"{TEAM_PREFIX[a.team]}_{colors[idx % len(colors)]}"
            if name not in self._icons:
                self._load(name)
            self._assigned[a.id] = name
        return name

    def color(self, world: World, a: Agent) -> tuple[int, int, int]:
        """Karakterin halka rengi (rota ve panel başlığı bu renkte)."""
        return self._ring[self.icon_name(world, a)]

    # --- boyut ------------------------------------------------------------
    def icon_px(self, cam: Camera) -> int:
        """Ekrandaki ikon çapı: zoom ile büyür ama okunur sınırlar içinde kalır."""
        px = self.size_world * cam.k * cam.zoom
        return int(max(self.min_px, min(self.max_px, round(px))))

    def _icon(self, name: str, size: int, civilian: bool) -> pygame.Surface:
        key = (name, size, civilian)
        surf = self._scaled.get(key)
        if surf is None:
            surf = pygame.transform.smoothscale(self._icons[name], (size, size))
            if civilian:
                surf = surf.copy()
                surf.set_alpha(self.civilian_alpha)
            self._scaled[key] = surf
        return surf

    # --- çizim ------------------------------------------------------------
    def draw_shots(self, surf: pygame.Surface, cam: Camera, world: World) -> None:
        """Son tick'teki atışlar: ateş edenin halka renginde kesik çizgi."""
        for sid, tid in world.combat.shots:
            a, b = world.agent(sid), world.agent(tid)
            p0, p1 = cam.g2s(a.x, a.y), cam.g2s(b.x, b.y)
            col = self.color(world, a)
            n = max(1, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) // 8))
            phase = int(world.time * 20) % 2       # titreşen kesik çizgi
            for i in range(phase, n, 2):
                t0, t1 = i / n, min(1.0, (i + 1) / n)
                pygame.draw.line(surf, col, (p0[0] + (p1[0] - p0[0]) * t0, p0[1] + (p1[1] - p0[1]) * t0),
                                 (p0[0] + (p1[0] - p0[0]) * t1, p0[1] + (p1[1] - p0[1]) * t1), 2)

    def _hp_bar(self, surf, rect: pygame.Rect, a: Agent, world: World) -> None:
        max_hp = world.combat.max_hp
        if a.hp >= max_hp - 1.0 and not a.in_combat(world.time):
            return
        w = max(18, rect.width)
        h = max(3, rect.width // 9)
        bar = pygame.Rect(0, 0, w, h)
        bar.midbottom = (rect.centerx, rect.top - 3)
        frac = max(0.0, min(1.0, a.hp / max_hp))
        col = (60, 220, 90) if frac > 0.6 else (240, 200, 40) if frac > 0.3 else (240, 60, 50)
        pygame.draw.rect(surf, self.col_outline, bar.inflate(2, 2))
        pygame.draw.rect(surf, (60, 60, 70), bar)
        pygame.draw.rect(surf, col, pygame.Rect(bar.x, bar.y, round(w * frac), h))

    def draw(self, surf: pygame.Surface, cam: Camera, world: World, selected: Agent | None) -> None:
        if selected is not None and selected.visible:
            self.draw_route(surf, cam, world, selected)
        self.draw_shots(surf, cam, world)
        size = self.icon_px(cam)
        half = size / 2
        # seçili karakter en üstte görünsün
        order = [a for a in world.agents if a.visible and a is not selected]
        if selected is not None and selected.visible:
            order.append(selected)
        for a in order:
            p = cam.g2s(a.x, a.y)
            name = self.icon_name(world, a)
            civ = a.team == THIEF and (a.civilian or a.concealed)
            icon = self._icon(name, size, civ)
            rect = icon.get_rect(center=(round(p[0]), round(p[1])))
            surf.blit(icon, rect)
            if a.concealed:
                # pusuda: halka renginde kesik çember (izleyici görür, karakterler görmez)
                col = self.color(world, a)
                r = half + 5
                for i in range(0, 12, 2):
                    a0, a1 = i * math.pi / 6, (i + 1) * math.pi / 6
                    pygame.draw.arc(surf, col, pygame.Rect(rect.centerx - r, rect.centery - r, 2 * r, 2 * r),
                                    a0, a1, 2)
            if a is selected:
                # halkanın dışında beyaz seçim çemberi (ikonun rengini örtmez)
                pygame.draw.circle(surf, self.col_outline, rect.center, half + 7, 5)
                pygame.draw.circle(surf, self.col_sel, rect.center, half + 6, 2)
            if a.team == THIEF and a.inv.carried_value > 0:
                # ganimet taşıyor: sağ üstte altın rozet
                br = max(4, size // 7)
                bc = (rect.right - br, rect.top + br)
                pygame.draw.circle(surf, self.col_outline, bc, br + 2)
                pygame.draw.circle(surf, self.col_loot, bc, br)
            self._hp_bar(surf, rect, a, world)

    def draw_route(self, surf: pygame.Surface, cam: Camera, world: World, a: Agent) -> None:
        pts = [cam.g2s(x, y) for x, y in a.remaining_polyline(world.graph)]
        col = self.color(world, a)
        width = max(self.route_width, round(self.icon_px(cam) / 9))
        if len(pts) >= 2:
            pygame.draw.lines(surf, self.col_outline, False, pts, width + 4)
            pygame.draw.lines(surf, col, False, pts, width)
        if a.goal is not None:
            g = cam.g2s(*world.graph.pos(a.goal))
            pygame.draw.circle(surf, self.col_outline, g, 12, 6)
            pygame.draw.circle(surf, col, g, 11, 3)
            pygame.draw.circle(surf, self.col_sel, g, 4)

    def agent_at(self, cam: Camera, world: World, sx: float, sy: float) -> Agent | None:
        """Tıklanan karakter: ikonun içine tıklamak yeter."""
        radius = max(self.pick_radius, self.icon_px(cam) / 2)
        best, best_d = None, radius ** 2
        for a in world.agents:
            if not a.visible:
                continue
            px, py = cam.g2s(a.x, a.y)
            d = (px - sx) ** 2 + (py - sy) ** 2
            if d < best_d:
                best, best_d = a, d
        return best
