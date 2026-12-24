"""Arka plan görseli, graf katmanı ve mekan isimleri."""
from __future__ import annotations

import math

import pygame

from sim.graph import CityGraph

from .camera import Camera

TUR_LABEL = {
    "soygun": "Soygun mekanı",
    "satis": "Satış noktası",
    "karakol": "Karakol",
    "legendary": "Legendary (banka/galeri)",
}


class MapView:
    def __init__(self, graph: CityGraph, bg: pygame.Surface, cfg: dict, label_font: pygame.font.Font):
        self.graph = graph
        self.bg = bg
        self.colors = {k: tuple(v) for k, v in cfg["colors"].items()}
        self.font = label_font
        self._bg_cache_key = None
        self._bg_cache: tuple[pygame.Surface, tuple[int, int]] | None = None
        self._label_cache: dict[str, pygame.Surface] = {}

    # --- arka plan ------------------------------------------------------
    def draw_background(self, surf: pygame.Surface, cam: Camera) -> None:
        key = (round(cam.zoom, 5), round(cam.ox, 2), round(cam.oy, 2), surf.get_size())
        if key != self._bg_cache_key:
            self._bg_cache_key = key
            self._bg_cache = self._render_bg(surf.get_size(), cam)
        if self._bg_cache:
            img, pos = self._bg_cache
            surf.blit(img, pos)

    def _render_bg(self, size, cam: Camera):
        """Sadece görünen parçayı kesip ekrana ölçekler (büyük zoomda da hızlı)."""
        vw, vh = size
        x0, y0 = cam.screen_to_img(0, 0)
        x1, y1 = cam.screen_to_img(vw, vh)
        ix0, iy0 = max(0, int(x0)), max(0, int(y0))
        ix1, iy1 = min(cam.img_w, int(x1) + 2), min(cam.img_h, int(y1) + 2)
        if ix1 <= ix0 or iy1 <= iy0:
            return None
        sub = self.bg.subsurface(pygame.Rect(ix0, iy0, ix1 - ix0, iy1 - iy0))
        sx, sy = cam.img_to_screen(ix0, iy0)
        w = max(1, round((ix1 - ix0) * cam.zoom))
        h = max(1, round((iy1 - iy0) * cam.zoom))
        scaled = pygame.transform.smoothscale(sub, (w, h)) if cam.zoom < 2.5 else pygame.transform.scale(sub, (w, h))
        return scaled, (round(sx), round(sy))

    # --- graf katmanı ---------------------------------------------------
    def draw_graph(self, surf: pygame.Surface, cam: Camera) -> None:
        c = self.colors
        z = max(1, round(cam.zoom))
        for e in self.graph.edges:
            pts = [cam.g2s(x, y) for x, y in e.points]
            if e.kopru:
                closed = e.id in self.graph.closed_edges
                col = c["edge_bridge_closed"] if closed else c["edge_bridge"]
                width = 3 + z
            elif e.giris:
                col, width = c["edge_giris"], 1
            else:
                col, width = c["edge_road"], 1 + z // 2
            if len(pts) >= 2:
                pygame.draw.lines(surf, col, False, pts, width)
            if e.kopru and e.id in self.graph.closed_edges:
                mid = pts[len(pts) // 2]
                self._draw_x(surf, mid, 6 + z * 2, col)
        r = 2 + z // 2
        for n in self.graph.nodes.values():
            col = c.get(f"node_{n.kind}", (255, 255, 255))
            p = cam.g2s(n.x, n.y)
            if n.kind == "mekan":
                pygame.draw.rect(surf, col, pygame.Rect(p[0] - r - 1, p[1] - r - 1, 2 * r + 2, 2 * r + 2), 1)
            else:
                pygame.draw.circle(surf, col, p, r)

    @staticmethod
    def _draw_x(surf, p, s, col):
        pygame.draw.line(surf, col, (p[0] - s, p[1] - s), (p[0] + s, p[1] + s), 3)
        pygame.draw.line(surf, col, (p[0] - s, p[1] + s), (p[0] + s, p[1] - s), 3)

    # --- mekan isimleri -------------------------------------------------
    def _label(self, text: str) -> pygame.Surface:
        surf = self._label_cache.get(text)
        if surf is None:
            t = self.font.render(text, True, self.colors["label_text"])
            pad = 3
            surf = pygame.Surface((t.get_width() + 2 * pad, t.get_height() + pad), pygame.SRCALPHA)
            pygame.draw.rect(surf, self.colors["label_bg"], surf.get_rect(), border_radius=4)
            surf.blit(t, (pad, pad // 2))
            self._label_cache[text] = surf
        return surf

    def draw_labels(self, surf: pygame.Surface, cam: Camera, selected_venue=None) -> None:
        # mekan karesinin altına yaz (kare ~ 30 görsel pikseli)
        below = 18 * cam.zoom
        for v in self.graph.venues:
            n = self.graph.nodes[v.node]
            sx, sy = cam.g2s(n.x, n.y)
            lab = self._label(v.name)
            r = lab.get_rect(midtop=(round(sx), round(sy + below)))
            surf.blit(lab, r)
            if v is selected_venue:
                pygame.draw.rect(surf, self.colors["selected"], r.inflate(4, 4), 2, border_radius=5)

    # --- soygun / kasa / satış göstergeleri ----------------------------
    def draw_activity(self, surf: pygame.Surface, cam: Camera, world) -> None:
        c = self.colors
        base_r = max(10, round(20 * cam.zoom))
        for a in world.agents:
            act = a.activity
            if act is None:
                continue
            n = self.graph.nodes[self.graph.venue_by_name[act.venue].node]
            sx, sy = cam.g2s(n.x, n.y)
            if act.kind == "rob":
                col = c["act_legendary"] if act.data.get("legendary") else c["act_rob"]
                r = base_r
            elif act.kind == "vault":
                col, r = c["act_vault"], base_r + 5
            else:
                col, r = c["act_sell"], base_r
            rect = pygame.Rect(0, 0, 2 * r, 2 * r)
            rect.center = (round(sx), round(sy))
            pygame.draw.circle(surf, c["agent_outline"], rect.center, r, 5)
            p = act.progress
            if p > 0:
                # saat yönünde, tepeden başlayan ilerleme yayı
                start = math.pi / 2 - 2 * math.pi * p
                pygame.draw.arc(surf, col, rect, start, math.pi / 2, 4)
        # kapalı köprüler (graf katmanı kapalıyken de görünsün)
        for b in self.graph.bridges:
            if not b.closed:
                continue
            for eid in b.edge_ids:
                pts = [cam.g2s(x, y) for x, y in self.graph.edges[eid].points]
                if len(pts) >= 2:
                    pygame.draw.lines(surf, c["edge_bridge_closed"], False, pts, 3)
            e = self.graph.edges[b.edge_ids[0]]
            mid = cam.g2s(*e.points[len(e.points) // 2])
            self._draw_x(surf, mid, 9, c["edge_bridge_closed"])
        # yerdeki legendary key (event): yanıp sönen altın elmas
        for gk in world.events_mgr.ground_keys:
            sx, sy = cam.g2s(gk.x, gk.y)
            r = 9 + round(3 * (math.sin(world.time * 5) + 1))
            pts = [(sx, sy - r), (sx + r, sy), (sx, sy + r), (sx - r, sy)]
            pygame.draw.polygon(surf, c["agent_outline"], [(x, y + 1) for x, y in pts])
            pygame.draw.polygon(surf, c["loot"], pts)
            pygame.draw.polygon(surf, (255, 255, 255), pts, 2)
            lab = self._label("LEGENDARY KEY")
            surf.blit(lab, lab.get_rect(midtop=(round(sx), round(sy + r + 3))))
        # banka / galeri alarmı: yanıp sönen kırmızı halka
        pulse = (math.sin(world.time * 6) + 1) / 2
        for name in world.alarms:
            n = self.graph.nodes[self.graph.venue_by_name[name].node]
            sx, sy = cam.g2s(n.x, n.y)
            r = base_r + 8 + round(pulse * 14 * max(1.0, cam.zoom))
            pygame.draw.circle(surf, c["alarm"], (sx, sy), r, 3)

    def venue_at(self, cam: Camera, sx: float, sy: float, radius_px: float):
        best, best_d = None, radius_px ** 2
        for v in self.graph.venues:
            n = self.graph.nodes[v.node]
            px, py = cam.g2s(n.x, n.y)
            # hem kareye hem altındaki isme tıklanabilsin
            for ty in (py, py + 18 * cam.zoom + 8):
                d = (px - sx) ** 2 + (ty - sy) ** 2
                if d < best_d:
                    best, best_d = v, d
        return best
