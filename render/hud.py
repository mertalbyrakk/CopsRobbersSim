"""İzleme ekranı düzeni: üst bar (butonlar), sağ sütun (sıralama, rekorlar, polisler,
eventler, olay günlüğü) ve alt şerit (karakter kartları). Harita kalan alana çizilir."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pygame

from sim.agent import POLICE, THIEF, Agent
from sim.events import EVENT_NAMES
from sim.fmt import money
from sim.inventory import LEGENDARY, RARE
from sim.world import World

from .labels import describe, records
from .ui import readable


# =====================================================================
# Düzen
# =====================================================================
@dataclass
class Layout:
    top: pygame.Rect
    side: pygame.Rect
    bottom: pygame.Rect
    map: pygame.Rect

    @classmethod
    def compute(cls, w: int, h: int, cfg: dict, aspect: float = 1.5) -> "Layout":
        """Harita solda, görselin en-boy oranında (aspect = genişlik/yükseklik) kalan alana
        sığar; sağda sabit genişlikte yan panel; haritanın altında kalan yer kart şeridi."""
        t, s, b_min = cfg["top_h"], cfg["side_w"], cfg["bottom_min_h"]
        left_w = max(200, w - s)
        avail_h = max(150, h - t - b_min)
        map_w, map_h = left_w, round(left_w / aspect)
        if map_h > avail_h:                      # yükseklik sınırlıyor: genişliği daralt
            map_h = avail_h
            map_w = round(map_h * aspect)
        map_rect = pygame.Rect(0, t, map_w, map_h)
        bottom = pygame.Rect(0, map_rect.bottom, left_w, h - map_rect.bottom)
        return cls(pygame.Rect(0, 0, w, t), pygame.Rect(w - s, t, s, h - t), bottom, map_rect)


class Theme:
    def __init__(self, cfg: dict):
        c, h = cfg["colors"], cfg["hud"]
        self.bg = tuple(h["bg"])
        self.panel = tuple(h["panel"])
        self.border = tuple(h["border"])
        self.text = tuple(c["panel_text"])
        self.accent = tuple(c["panel_accent"])
        self.dim = tuple(h["dim"])
        self.btn = tuple(h["button"])
        self.btn_hover = tuple(h["button_hover"])
        self.btn_on = tuple(h["button_on"])
        self.state = {k: tuple(v) for k, v in h["state_colors"].items()}
        self.level = {int(k): tuple(v) for k, v in cfg["card"]["level_colors"].items()}
        names = cfg["fonts"]["names"]
        self.f = pygame.font.SysFont(names, h["font"])
        self.f_bold = pygame.font.SysFont(names, h["font"], bold=True)
        self.f_small = pygame.font.SysFont(names, h["small_font"])
        self.f_head = pygame.font.SysFont(names, h["head_font"], bold=True)


def fit(font: pygame.font.Font, text: str, width: int) -> str:
    """Metni genişliğe sığacak şekilde kısaltır."""
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


# =====================================================================
# Butonlar ve üst bar
# =====================================================================
@dataclass
class Button:
    key: str
    rect: pygame.Rect
    label: str
    on_click: Callable[[], None]
    active: bool = False        # açık/kapalı anahtar ya da çalışan event
    enabled: bool = True
    tooltip: str = ""


def draw_button(surf: pygame.Surface, t: Theme, b: Button, font: pygame.font.Font) -> bool:
    """Butonu çizer; fare üstündeyse True döner."""
    hov = b.rect.collidepoint(pygame.mouse.get_pos()) and b.enabled
    col = t.btn_on if b.active else (t.btn_hover if hov else t.btn)
    pygame.draw.rect(surf, col, b.rect, border_radius=6)
    pygame.draw.rect(surf, t.accent if b.active else t.border, b.rect, 1, border_radius=6)
    txt = font.render(b.label, True, t.text if b.enabled else t.dim)
    surf.blit(txt, txt.get_rect(center=b.rect.center))
    return hov


class Toolbar:
    def __init__(self, theme: Theme):
        self.t = theme
        self.buttons: list[Button] = []
        self.hover: str | None = None

    def build(self, rect: pygame.Rect, specs: list[tuple]) -> None:
        """specs: (anahtar, etiket, tıklama, aktif, etkin) ya da None = ayraç."""
        self.buttons = []
        x = rect.x + 8
        for spec in specs:
            if spec is None:
                x += 14
                continue
            key, label, cb, active, enabled = spec
            w = self.t.f.size(label)[0] + 20
            self.buttons.append(Button(key, pygame.Rect(x, rect.y + 7, w, rect.h - 14), label, cb,
                                       active, enabled))
            x += w + 6

    def draw(self, surf: pygame.Surface, rect: pygame.Rect, right_text: str) -> None:
        pygame.draw.rect(surf, self.t.panel, rect)
        pygame.draw.line(surf, self.t.border, rect.bottomleft, rect.bottomright)
        self.hover = None
        for b in self.buttons:
            if draw_button(surf, self.t, b, self.t.f):
                self.hover = b.key
        rt = self.t.f_bold.render(right_text, True, self.t.accent)
        surf.blit(rt, rt.get_rect(midright=(rect.right - 12, rect.centery)))

    def click(self, pos) -> bool:
        for b in self.buttons:
            if b.enabled and b.rect.collidepoint(pos):
                b.on_click()
                return True
        return False


# =====================================================================
# Sağ sütun
# =====================================================================
class Sidebar:
    """Sağ yan panel: seçili karakter, sıralama, polisler, rekorlar, eventler, olay günlüğü."""

    def __init__(self, theme: Theme, color_of, char_panel=None):
        self.t = theme
        self.color_of = color_of
        self.char_panel = char_panel
        self.row_hits: list[tuple[pygame.Rect, int]] = []   # tıklanabilir satırlar -> ajan id

    def _head(self, surf, x, y, w, text) -> int:
        h = self.t.f_head.render(text, True, self.t.accent)
        surf.blit(h, (x, y))
        y += h.get_height() + 2
        pygame.draw.line(surf, self.t.border, (x, y), (x + w, y))
        return y + 4

    def draw(self, surf: pygame.Surface, rect: pygame.Rect, world: World, selected: Agent | None) -> None:
        t = self.t
        pygame.draw.rect(surf, t.panel, rect)
        pygame.draw.line(surf, t.border, rect.topleft, rect.bottomleft)
        self.row_hits = []
        x, w = rect.x + 14, rect.w - 28
        y = rect.y + 10
        lh, sl = t.f.get_linesize(), t.f_small.get_linesize()

        # --- seçili karakter
        y = self._head(surf, x, y, w, "Karakter")
        if selected is not None and self.char_panel is not None:
            y += self.char_panel.draw(surf, x, y, w, world, selected) + 8
        else:
            if self.char_panel is not None:
                self.char_panel.slot_hits = []
            surf.blit(t.f_small.render("Haritada, alttaki kartlarda ya da listede bir karaktere tıkla",
                                       True, t.dim), (x, y))
            y += sl + 10

        # --- sıralama (tek satır)
        y = self._head(surf, x, y, w, "Sıralama (toplam güvene alınan)")
        for i, a in enumerate(world.leaderboard(), 1):
            row = pygame.Rect(rect.x + 4, y - 1, rect.w - 8, lh)
            if a is selected:
                pygame.draw.rect(surf, t.btn_hover, row, border_radius=4)
            pygame.draw.circle(surf, self.color_of(a), (x + 5, y + lh // 2), 5)
            surf.blit(t.f.render(f"{i}. {a.name}", True, readable(self.color_of(a))), (x + 14, y))
            surf.blit(t.f_small.render(f"L{a.level}", True, t.level.get(a.level, t.text)), (x + 128, y + 2))
            surf.blit(t.f.render(f"{money(a.inv.total_banked):>11s}", True, t.text), (x + 150, y))
            surf.blit(t.f_small.render(fit(t.f_small, f"taşınan {money(a.inv.carried_value)}  "
                                                      f"Ö/Ö {a.inv.kills}/{a.inv.deaths}", w - 255),
                                       True, t.dim), (x + 255, y + 2))
            self.row_hits.append((row, a.id))
            y += lh
        y += 6

        # --- polisler
        y = self._head(surf, x, y, w, "Polisler (level, tutuklama, biriken para)")
        cops = sorted((a for a in world.agents if a.team == POLICE), key=lambda a: (-a.inv.arrest_income, a.id))
        for a in cops:
            row = pygame.Rect(rect.x + 4, y - 1, rect.w - 8, lh)
            if a is selected:
                pygame.draw.rect(surf, t.btn_hover, row, border_radius=4)
            pygame.draw.circle(surf, self.color_of(a), (x + 5, y + lh // 2), 5)
            surf.blit(t.f.render(a.name, True, readable(self.color_of(a))), (x + 14, y))
            surf.blit(t.f_small.render(f"L{a.level}", True, t.level.get(a.level, t.text)), (x + 128, y + 2))
            surf.blit(t.f.render(f"{a.inv.arrests:3d}   {money(a.inv.arrest_income):>10s}", True, t.text),
                      (x + 150, y))
            self.row_hits.append((row, a.id))
            y += lh
        y += 6

        # --- rekorlar (iki sütun)
        y = self._head(surf, x, y, w, "Rekorlar")
        recs = records(world)
        half = (len(recs) + 1) // 2
        col_w = w // 2
        for i, (title, value) in enumerate(recs):
            cx = x + (0 if i < half else col_w)
            cy = y + (i if i < half else i - half) * 2 * sl
            surf.blit(t.f_small.render(title, True, t.dim), (cx, cy))
            surf.blit(t.f_small.render(fit(t.f_small, value, col_w - 8), True, t.text), (cx, cy + sl - 2))
        y += half * 2 * sl + 4

        # --- köprüler ve eventler
        y = self._head(surf, x, y, w, "Köprüler ve eventler")
        bridges = "   ".join(f"{b.name}: {'KAPALI' if b.closed else 'açık'}" for b in world.graph.bridges)
        surf.blit(t.f_small.render(fit(t.f_small, bridges, w), True,
                                   t.state["danger"] if any(b.closed for b in world.graph.bridges) else t.text),
                  (x, y))
        y += sl
        ev = world.events_mgr
        active = []
        if ev.active("bridge_closed"):
            active.append(f"Köprü kapalı: {ev.remaining('bridge_closed'):.0f} sn")
        off = [a for a in world.agents if a.state == "off_duty"]
        if off:
            active.append(f"Vardiya: {len(off)} polis dışarıda")
        for gk in ev.ground_keys:
            active.append(f"Yerde legendary key (düğüm {gk.node})")
        for v, rid in world.alarms.items():
            active.append(f"ALARM: {v} ({world.agent(rid).name})")
        surf.blit(t.f_small.render(fit(t.f_small, "   ".join(active) or "Aktif event yok", w), True,
                                   t.state["loot"] if active else t.dim), (x, y))
        y += sl + 6

        # --- olay günlüğü (kalan yükseklik)
        y = self._head(surf, x, y, w, "Olay günlüğü")
        n = max(0, (rect.bottom - 8 - y) // sl)
        events = list(world.events)[-n:] if n else []
        for e in events:
            clock = f"{int(e.time // 60):02d}:{int(e.time % 60):02d}"
            col = (t.state["danger"] if e.kind in ("alarm", "kill", "ambush", "arrest")
                   else t.state["loot"] if e.broadcast or e.kind in ("exit", "shop", "level_up", "event")
                   else t.text)
            surf.blit(t.f_small.render(fit(t.f_small, f"{clock}  {e.text}", w), True, col), (x, y))
            y += sl

    def click(self, pos) -> int | None:
        for r, aid in self.row_hits:
            if r.collidepoint(pos):
                return aid
        return None


# =====================================================================
# Alt şerit: karakter kartları
# =====================================================================
class CardStrip:
    SLOTS = (("silah", "weapon_level"), ("zirh", "armor_level"), ("araba", "car_level"))

    def __init__(self, theme: Theme, agents_view, item_dir, cfg: dict):
        self.t = theme
        self.av = agents_view
        self.item_dir = item_dir
        self.cfg = cfg
        self.team = THIEF
        self.hits: list[tuple[pygame.Rect, int]] = []
        self.tab_hits: list[tuple[pygame.Rect, str]] = []
        self._items: dict = {}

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

    def draw(self, surf: pygame.Surface, rect: pygame.Rect, world: World, selected: Agent | None) -> None:
        t = self.t
        pygame.draw.rect(surf, t.bg, rect)
        pygame.draw.line(surf, t.border, rect.topleft, rect.topright)
        # sekmeler
        self.tab_hits = []
        tx = rect.x + 8
        for team, label in ((THIEF, "Hırsızlar"), (POLICE, "Polisler")):
            r = pygame.Rect(tx, rect.y + 4, t.f.size(label)[0] + 18, 22)
            pygame.draw.rect(surf, t.btn_on if self.team == team else t.btn, r, border_radius=5)
            surf.blit(t.f.render(label, True, t.text), (r.x + 9, r.y + 2))
            self.tab_hits.append((r, team))
            tx = r.right + 6
        agents = [a for a in world.agents if a.team == self.team]
        self.hits = []
        if not agents:
            return
        gap = 6
        top = rect.y + 30
        cw = (rect.w - 16 - gap * (len(agents) - 1)) // len(agents)
        ch = rect.bottom - top - 6
        for i, a in enumerate(agents):
            r = pygame.Rect(rect.x + 8 + i * (cw + gap), top, cw, ch)
            self._card(surf, r, world, a, a is selected)
            self.hits.append((r, a.id))

    def _card(self, surf, r: pygame.Rect, world: World, a: Agent, selected: bool) -> None:
        t = self.t
        ring = self.av.color(world, a)
        pygame.draw.rect(surf, t.panel, r, border_radius=8)
        pygame.draw.rect(surf, (255, 255, 255) if selected else ring, r, 2 if selected else 1, border_radius=8)
        pad = 6
        icon_px = 34
        dim = not a.visible
        icon = self.av._icon(self.av.icon_name(world, a), icon_px, dim or (a.team == THIEF and a.civilian))
        surf.blit(icon, (r.x + pad, r.y + pad))
        x = r.x + pad + icon_px + 6
        w = r.right - pad - x
        surf.blit(t.f_bold.render(fit(t.f_bold, a.name, w), True, readable(ring)), (x, r.y + pad - 2))
        sub = a.personality.type_name if a.personality else ""
        lv = t.f_small.render(f"L{a.level}", True, t.level.get(a.level, t.text))
        surf.blit(lv, (x, r.y + pad + 16))
        surf.blit(t.f_small.render(fit(t.f_small, sub, w - lv.get_width() - 6), True, t.dim),
                  (x + lv.get_width() + 6, r.y + pad + 16))
        y = r.y + pad + icon_px + 4
        # can çubuğu
        frac = max(0.0, min(1.0, a.hp / world.combat.max_hp))
        hp_col = (60, 220, 90) if frac > 0.6 else (240, 200, 40) if frac > 0.3 else (240, 60, 50)
        bar = pygame.Rect(r.x + pad, y, r.w - 2 * pad, 5)
        pygame.draw.rect(surf, (40, 45, 60), bar, border_radius=2)
        pygame.draw.rect(surf, hp_col, pygame.Rect(bar.x, bar.y, round(bar.w * frac), 5), border_radius=2)
        y += 9
        # durum
        text, key = describe(world, a)
        surf.blit(t.f_small.render(fit(t.f_small, text, r.w - 2 * pad), True, t.state[key]), (r.x + pad, y))
        y += t.f_small.get_linesize()
        # eşya slotları
        s = min(26, (r.w - 2 * pad - 8) // 3)
        for j, (kind, attr) in enumerate(self.SLOTS):
            lvl = getattr(a, attr)
            sr = pygame.Rect(r.x + pad + j * (s + 4), y, s, s)
            pygame.draw.rect(surf, t.bg, sr, border_radius=4)
            if lvl <= 0:
                pygame.draw.rect(surf, t.border, sr, 1, border_radius=4)
                img = self._item(kind, 1, s - 4, True)
            else:
                pygame.draw.rect(surf, t.level.get(lvl, t.border), sr, 1, border_radius=4)
                img = self._item(kind, lvl, s - 4, False)
            surf.blit(img, img.get_rect(center=sr.center))
        y += s + 3
        # ganimet ve anahtarlar (hırsız) / tutuklama (polis)
        if a.team == THIEF:
            loot = a.inv.carried_value
            surf.blit(t.f_small.render(fit(t.f_small, f"Taşınan {money(loot)}", r.w - 2 * pad), True,
                                       t.state["loot"] if loot > 0 else t.dim), (r.x + pad, y))
            y += t.f_small.get_linesize()
            rare = sum(1 for k in a.inv.keys if k.kind == RARE)
            leg = sum(1 for k in a.inv.keys if k.kind == LEGENDARY)
            keys = []
            if rare:
                keys.append(f"rare ×{rare}")
            if leg:
                keys.append(f"LEGENDARY ×{leg}")
            surf.blit(t.f_small.render(fit(t.f_small, "Anahtar: " + (", ".join(keys) or "—"), r.w - 2 * pad),
                                       True, t.state["loot"] if leg else (t.text if rare else t.dim)),
                      (r.x + pad, y))
        else:
            surf.blit(t.f_small.render(fit(t.f_small, f"Tutuklama {a.inv.arrests}", r.w - 2 * pad), True, t.text),
                      (r.x + pad, y))
            y += t.f_small.get_linesize()
            surf.blit(t.f_small.render(fit(t.f_small, money(a.inv.arrest_income), r.w - 2 * pad), True, t.dim),
                      (r.x + pad, y))

    def click(self, pos) -> int | None:
        for r, team in self.tab_hits:
            if r.collidepoint(pos):
                self.team = team
                return -1
        for r, aid in self.hits:
            if r.collidepoint(pos):
                return aid
        return None
