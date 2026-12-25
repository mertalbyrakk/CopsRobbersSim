"""Seçili mekanın bilgi kutusu."""
from __future__ import annotations

import pygame

from sim.fmt import money
from sim.graph import Venue
from sim.world import World

from .map_view import TUR_LABEL

ADA = {"sol": "Sol ada", "orta": "Orta ada", "sag": "Sağ ada", None: "—"}


def readable(col, amount: float = 0.35):
    """Koyu panel üstünde okunur olsun diye rengi beyaza doğru açar (tonu korur)."""
    return tuple(round(c + (255 - c) * amount) for c in col)


class UI:
    def __init__(self, cfg: dict, font: pygame.font.Font):
        c = cfg["colors"]
        self.bg = tuple(c["panel_bg"])
        self.text = tuple(c["panel_text"])
        self.accent = tuple(c["panel_accent"])
        self.thief_col = tuple(c["thief"])
        self.alarm_col = tuple(c["alarm"])
        self.font = font
        self.line_h = font.get_linesize()

    # --- temel panel ----------------------------------------------------
    def panel(self, surf: pygame.Surface, lines, anchor: str, at: tuple[int, int] | None = None,
              margin: int = 10) -> pygame.Rect:
        """lines: [(metin, renk|None)]. anchor: rect'in hangi köşesi `at`'a otursun."""
        rendered = [self.font.render(t, True, col or self.text) for t, col in lines]
        w = max((r.get_width() for r in rendered), default=0) + 20
        h = len(rendered) * self.line_h + 14
        rect = pygame.Rect(0, 0, w, h)
        sw, sh = surf.get_size()
        default = {"topleft": (margin, margin), "topright": (sw - margin, margin),
                   "bottomleft": (margin, sh - margin), "bottomright": (sw - margin, sh - margin)}
        setattr(rect, anchor, at or default[anchor])
        box = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(box, self.bg, box.get_rect(), border_radius=8)
        pygame.draw.rect(box, self.accent, box.get_rect(), 1, border_radius=8)
        surf.blit(box, rect)
        for i, r in enumerate(rendered):
            surf.blit(r, (rect.x + 10, rect.y + 7 + i * self.line_h))
        return rect

    def draw_venue(self, surf, world: World, venue: Venue) -> None:
        self.panel(surf, self._venue_lines(world, venue), "bottomleft")

    def _venue_lines(self, world: World, v: Venue):
        lines = [(v.name, self.accent),
                 (f"Tür: {TUR_LABEL.get(v.tur, v.tur)}", None),
                 (f"Ada: {ADA.get(v.ada, v.ada)}   Giriş sayısı: {v.entrance_count}", None)]
        spec = world.rules.specs.get(v.name)
        if spec is None:
            return lines
        lines.append((f"Soygun: {spec.rob_sec:.0f} sn, {money(spec.loot)}", None))
        if spec.requires_legendary:
            lines.append(("Legendary key ister, kasası yok", None))
        else:
            lines.append((f"Rare key düşürme: %{spec.rare_key_p * 100:.0f}", None))
            lines.append((f"Kasa: {spec.vault_sec:.0f} sn, {money(spec.vault_cash)}, "
                          f"legendary %{spec.vault_legendary_p * 100:.0f}", None))
        st = world.venue_states[v.name]
        if st.robber is not None:
            a = world.agent(st.robber)
            p = a.activity.progress * 100 if a.activity else 0
            lines.append((f"ŞU AN SOYULUYOR: {a.name} (%{p:.0f})",
                          self.alarm_col if v.name in world.alarms else self.thief_col))
        since = world.time - st.last_robbed_at
        if since < 1e8:
            left = max(0.0, world.rules.cd_other - since)
            lines.append((f"Son soygun {since:.0f} sn önce"
                          + (f", başkaları için {left:.0f} sn bekleme" if left > 0 else ""), None))
        return lines
