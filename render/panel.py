"""Yan paneldeki seçili karakter paneli. Her karede karakterin o anki durumundan
çizilir, bu yüzden level atlama, eşya alma ya da kaybetme anında görünür.

Hırsız: üstündeki ganimet, güvendeki para, level, can, anahtarlar, aktif kombo.
Polis:  biriken para, level, can, tutuklama sayısı.
Altta karakterin son 5 olayı. Eşya ikonlarının üstüne gelince bilgi kutusu açılır.
"""
from __future__ import annotations

from pathlib import Path

import pygame

from sim.agent import POLICE, THIEF, Agent
from sim.economy import ITEM_NAMES
from sim.fmt import money
from sim.inventory import LEGENDARY, RARE
from sim.world import World

from .hud import Theme, fit
from .labels import describe
from .ui import readable

SLOTS = (("silah", "weapon", "weapon_level"), ("zirh", "armor", "armor_level"),
         ("araba", "car", "car_level"))


class CharacterPanel:
    def __init__(self, theme: Theme, agents_view, item_dir: Path, cfg: dict):
        self.t = theme
        self.av = agents_view
        self.item_dir = item_dir
        self.cfg = cfg
        self.slot_px = cfg["panel"]["slot_px"]
        self.icon_px = cfg["panel"]["icon_px"]
        self._items: dict = {}
        self.slot_hits: list[tuple[pygame.Rect, list[str]]] = []   # bilgi kutusu alanları

    def _item(self, kind, level, size, ghost):
        key = (kind, level, size, ghost)
        img = self._items.get(key)
        if img is None:
            src = pygame.image.load(str(self.item_dir / f"{kind}_{max(1, level)}.png")).convert_alpha()
            img = pygame.transform.smoothscale(src, (size, size))
            if ghost:
                img = pygame.transform.grayscale(img)
                img.set_alpha(self.cfg["card"]["empty_alpha"])
            self._items[key] = img
        return img

    # --- eşya bilgisi -------------------------------------------------------
    def item_info(self, world: World, a: Agent, kind: str) -> list[str]:
        cb, eco = world.combat, world.economy
        mv = world.cfg["movement"]
        attr = dict((k, at) for _, k, at in SLOTS)[kind]
        lvl = getattr(a, attr)
        name = ITEM_NAMES[kind]
        lines = [f"{name} {'Lv' + str(lvl) if lvl > 0 else 'yok'}"]
        if a.team == POLICE:
            if kind == "weapon":
                lines.append(f"Polis gücü {cb.power(a):.0f} · Menzil {cb.range(a):.0f}")
            elif kind == "car":
                mult = float(mv["car_speed"]["police"][str(lvl)])
                lines.append(f"Hız ×{mult:.2f} ({a.speed:.0f} birim/sn)".replace(".", ","))
            else:
                lines.append("Polisin gücü levele bağlı (zırh dahil)")
            nxt = eco.police_thresholds.get(a.level + 1)
            lines.append(f"Level {a.level + 1}: {money(nxt)} kazançta, ekipman otomatik yükselir"
                         if nxt else "En üst level")
            return lines
        if kind == "weapon":
            lines.append(f"Güç +{cb.t_weapon[lvl]:.0f} · Menzil {cb.t_range[lvl]:.0f}")
        elif kind == "armor":
            lines.append(f"Güç +{cb.t_armor[lvl]:.0f}" if lvl > 0 else "Zırh yok, güç +0")
        else:
            mult = float(mv["car_speed"]["thief"][str(lvl)])
            lines.append(f"Hız ×{mult:.2f} ({a.speed:.0f} birim/sn)".replace(".", ","))
        prices = eco.prices[kind]
        nxt = next((l for l in sorted(prices) if l > lvl), None)
        if nxt is None:
            lines.append("En üst seviye")
        else:
            need = "" if nxt <= a.level else f" (level {nxt} gerekir)"
            lines.append(f"Sonraki: {name} {nxt}, {money(prices[nxt])}{need}")
        if lvl > a.level:
            lines.append("Öldürdüğü birinden aldı (levelinin üstünde)")
        return lines

    # --- çizim --------------------------------------------------------------
    def draw(self, surf: pygame.Surface, x: int, y: int, w: int, world: World, a: Agent) -> int:
        """Paneli (x, y)'den başlayarak çizer, kullanılan yüksekliği döner."""
        t = self.t
        top = y
        ring = self.av.color(world, a)
        self.slot_hits = []
        lh, sl = t.f.get_linesize(), t.f_small.get_linesize()

        # başlık: ikon, isim, tür, level, can
        icon = self.av._icon(self.av.icon_name(world, a), self.icon_px, False)
        surf.blit(icon, (x, y))
        tx = x + self.icon_px + 10
        surf.blit(t.f_head.render(a.name, True, readable(ring)), (tx, y))
        kind = "Hırsız" if a.team == THIEF else "Polis"
        if a.team == THIEF:
            kind += "  ·  sivil" if a.civilian else "  ·  hırsız olarak biliniyor"
        surf.blit(t.f_small.render(kind, True, t.text), (tx, y + 20))
        pers = a.personality
        if pers is not None:
            surf.blit(t.f_small.render(fit(t.f_small, f"{pers.type_name}: {pers.short()}", w - (tx - x)),
                                       True, t.dim), (tx, y + 20 + sl))
        lv = t.f_bold.render(f"Level {a.level}", True, t.level.get(a.level, t.text))
        surf.blit(lv, (tx, y + 20 + 2 * sl))
        cb = world.combat
        surf.blit(t.f_small.render(f"   Güç {cb.power(a):.0f} · Menzil {cb.range(a):.0f} · Hız {a.speed:.0f}",
                                   True, t.dim), (tx + lv.get_width(), y + 22 + 2 * sl))
        y += max(self.icon_px, 20 + 3 * sl + 4) + 6
        frac = max(0.0, min(1.0, a.hp / cb.max_hp))
        hp_col = (60, 220, 90) if frac > 0.6 else (240, 200, 40) if frac > 0.3 else (240, 60, 50)
        bar = pygame.Rect(x, y, w, 12)
        pygame.draw.rect(surf, (40, 45, 60), bar, border_radius=5)
        pygame.draw.rect(surf, hp_col, pygame.Rect(x, y, round(w * frac), 12), border_radius=5)
        hp_text = f"Can {a.hp:.0f} / {cb.max_hp:.0f}"
        shadow = t.f_small.render(hp_text, True, (0, 0, 0))
        hp = t.f_small.render(hp_text, True, (255, 255, 255))
        r = hp.get_rect(center=bar.center)
        surf.blit(shadow, r.move(1, 1))
        surf.blit(hp, r)
        y += 18
        state, key = describe(world, a)
        surf.blit(t.f.render(fit(t.f, f"Durum: {state}", w), True, t.state[key]), (x, y))
        y += lh + 4

        # eşya slotları (üstüne gelince bilgi kutusu)
        s = self.slot_px
        gap = 10
        for i, (icon_kind, kind, attr) in enumerate(SLOTS):
            lvl = getattr(a, attr)
            r = pygame.Rect(x + i * (s + gap), y, s, s)
            pygame.draw.rect(surf, t.bg, r, border_radius=8)
            if lvl <= 0:
                self._dashed(surf, r, t.border)
                img = self._item(icon_kind, 1, s - 10, True)
                cap, col = f"{ITEM_NAMES[kind]}: yok", t.dim
            else:
                lc = t.level.get(lvl, t.border)
                pygame.draw.rect(surf, lc, r, 2, border_radius=8)
                img = self._item(icon_kind, lvl, s - 10, False)
                cap, col = f"{ITEM_NAMES[kind]} Lv{lvl}", readable(lc, 0.2)
            surf.blit(img, img.get_rect(center=r.center))
            c = t.f_small.render(cap, True, col)
            surf.blit(c, c.get_rect(midtop=(r.centerx, r.bottom + 2)))
            self.slot_hits.append((r, self.item_info(world, a, kind)))
        y += s + sl + 8

        # değerler
        def row(label, value, col=None):
            nonlocal y
            surf.blit(t.f.render(label, True, t.dim), (x, y))
            surf.blit(t.f_bold.render(fit(t.f_bold, value, w - 170), True, col or t.text), (x + 170, y))
            y += lh

        inv = a.inv
        if a.team == THIEF:
            row("Üstündeki ganimet", f"{money(inv.carried_value)}  (eşya {money(inv.goods)}, nakit "
                                     f"{money(inv.cash)})", t.state["loot"] if inv.carried_value else None)
            nxt = world.economy.prices["level"].get(a.level + 1)
            row("Güvendeki para", money(inv.banked) + (f"  / level {a.level + 1}: {money(nxt)}" if nxt else
                                                        "  (en üst level)"))
            row("Toplam kazanç", f"{money(inv.total_banked)}  (harcanan {money(inv.spent)})")
            bonus = world.rules.combo_bonus(inv.combo)
            row("Aktif kombo", f"{inv.combo} soygun  (+%{bonus * 100:.0f} satış bonusu)")
            rare = [k.venue for k in inv.keys if k.kind == RARE]
            leg = sum(1 for k in inv.keys if k.kind == LEGENDARY)
            keys = ([f"Legendary ×{leg}"] if leg else []) + [f"Rare: {v}" for v in rare]
            row("Anahtarlar", ", ".join(keys) or "—", t.state["loot"] if leg else None)
            row("Ö/Ö · tutuklandı", f"{inv.kills}/{inv.deaths}  ·  {inv.arrested}")
        else:
            nxt = world.economy.police_thresholds.get(a.level + 1)
            row("Biriken para", money(inv.arrest_income) + (f"  / level {a.level + 1}: {money(nxt)}"
                                                            if nxt else "  (en üst level)"))
            row("Tutuklama", str(inv.arrests))
            row("Yenildi", str(inv.defeated))
        y += 4

        # son 5 olay
        surf.blit(t.f_bold.render("Son olaylar", True, t.accent), (x, y))
        y += lh
        notes = world.agent_notes(a, 5)
        if not notes:
            surf.blit(t.f_small.render("(henüz yok)", True, t.dim), (x, y))
            y += sl
        for tm, text in reversed(notes):
            clock = f"{int(tm // 60):02d}:{int(tm % 60):02d}"
            surf.blit(t.f_small.render(clock, True, t.dim), (x, y))
            surf.blit(t.f_small.render(fit(t.f_small, text, w - 50), True, t.text), (x + 46, y))
            y += sl
        return y - top

    def draw_tooltip(self, surf: pygame.Surface, mouse) -> None:
        for r, lines in self.slot_hits:
            if r.collidepoint(mouse):
                t = self.t
                rendered = [t.f_bold.render(lines[0], True, t.accent)] + \
                           [t.f_small.render(ln, True, t.text) for ln in lines[1:]]
                w = max(x.get_width() for x in rendered) + 16
                h = sum(x.get_height() for x in rendered) + 12
                box = pygame.Rect(mouse[0] + 14, mouse[1] + 14, w, h)
                box.clamp_ip(surf.get_rect())
                pygame.draw.rect(surf, (8, 14, 28), box, border_radius=6)
                pygame.draw.rect(surf, t.accent, box, 1, border_radius=6)
                yy = box.y + 6
                for img in rendered:
                    surf.blit(img, (box.x + 8, yy))
                    yy += img.get_height()
                return

    @staticmethod
    def _dashed(surf, rect, col, dash=6):
        for x in range(rect.left + 4, rect.right - 4, dash * 2):
            pygame.draw.line(surf, col, (x, rect.top), (min(x + dash, rect.right - 4), rect.top))
            pygame.draw.line(surf, col, (x, rect.bottom - 1), (min(x + dash, rect.right - 4), rect.bottom - 1))
        for y in range(rect.top + 4, rect.bottom - 4, dash * 2):
            pygame.draw.line(surf, col, (rect.left, y), (rect.left, min(y + dash, rect.bottom - 4)))
            pygame.draw.line(surf, col, (rect.right - 1, y), (rect.right - 1, min(y + dash, rect.bottom - 4)))
