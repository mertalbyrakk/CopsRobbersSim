"""Maç öncesi kadro ekranı: her kişilikten kaç kişi oynayacağı + ve − ile seçilir."""
from __future__ import annotations

import pygame

from sim.agent import POLICE, THIEF
from sim.config import resolve

from .hud import Button, Theme, draw_button, fit

SIDES = ((THIEF, "Hırsızlar", "hirsiz"), (POLICE, "Polisler", "polis"))


class SetupScreen:
    """counts[takım][kişilik] = kişi sayısı. result: None (seçiliyor), "start", "resume", "quit"."""

    def __init__(self, rcfg: dict, pers_cfg: dict, can_resume: bool = False):
        self.rcfg, self.can_resume = rcfg, can_resume
        self.t = Theme(rcfg)
        s, names = rcfg["setup"], rcfg["fonts"]["names"]
        self.max = {THIEF: s["thief_max"], POLICE: s["police_max"]}
        self.f_title = pygame.font.SysFont(names, s["title_font"], bold=True)
        self.f_big = pygame.font.SysFont(names, s["font"], bold=True)
        self.types = {team: pers_cfg[f"{team}_types"] for team, _, _ in SIDES}
        self.default = {team: dict(pers_cfg[f"{team}_roster"]) for team, _, _ in SIDES}
        self.counts = {team: {n: int(self.default[team].get(n, 0)) for n in self.types[team]}
                       for team, _, _ in SIDES}
        self.icons, icon_dir = {}, resolve(rcfg["icons"]["dir"])
        for team, _, prefix in SIDES:
            color = rcfg["icons"][f"{team}_colors"][0]
            img = pygame.image.load(str(icon_dir / f"{prefix}_{color}.png")).convert_alpha()
            self.icons[team] = pygame.transform.smoothscale(img, (40, 40))
        self.buttons: list[Button] = []
        self.result: str | None = None

    # --- seçim ---------------------------------------------------------------
    def total(self, team: str) -> int:
        return sum(self.counts[team].values())

    def change(self, team: str, name: str, d: int) -> None:
        n = self.counts[team][name] + d
        if n >= 0 and (d < 0 or self.total(team) < self.max[team]):
            self.counts[team][name] = n

    def roster(self, team: str) -> dict[str, int]:
        return {name: n for name, n in self.counts[team].items() if n}

    def set_counts(self, rosters: dict[str, dict]) -> None:
        for team, counts in self.counts.items():
            for name in counts:
                counts[name] = int(rosters[team].get(name, 0))

    @property
    def ready(self) -> bool:
        return self.total(THIEF) > 0            # polissiz maç olur, hırsızsız olmaz

    def _finish(self, result: str) -> None:
        self.result = result

    # --- olaylar --------------------------------------------------------------
    def handle(self, ev) -> None:
        if ev.type == pygame.QUIT:
            self.result = "quit"
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.result = "resume" if self.can_resume else "quit"
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.ready:
                self.result = "start"
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.click(ev.pos)

    def click(self, pos) -> None:
        for b in self.buttons:
            if b.enabled and b.rect.collidepoint(pos):
                b.on_click()
                return

    # --- çizim ----------------------------------------------------------------
    def draw(self, surf: pygame.Surface) -> None:
        t, (w, h) = self.t, surf.get_size()
        surf.fill(t.bg)
        self.buttons = []
        rows = max(len(x) for x in self.types.values())
        row_h, gap = 72, 24
        total_w = min(1240, w - 40)
        card_w, card_h = (total_w - gap) // 2, 64 + rows * row_h + 12
        x0, y0 = (w - total_w) // 2, max(20, (h - card_h - 240) // 2)
        title = self.f_title.render("Kadroyu kur", True, t.accent)
        surf.blit(title, title.get_rect(midtop=(w // 2, y0)))
        sub = t.f.render("Her kişilikten kaç kişi oynasın?", True, t.dim)
        surf.blit(sub, sub.get_rect(midtop=(w // 2, y0 + title.get_height() + 4)))
        top = y0 + title.get_height() + 44
        for i, (team, label, _) in enumerate(SIDES):
            self._card(surf, pygame.Rect(x0 + i * (card_w + gap), top, card_w, card_h), team, label, row_h)

        # alt butonlar
        specs = [("default", "Varsayılan kadro", lambda: self.set_counts(self.default), False, True)]
        if self.can_resume:
            specs.append(("resume", "Maça dön", lambda: self._finish("resume"), False, True))
        specs.append(("start", "Yeni maçı başlat" if self.can_resume else "Başlat",
                      lambda: self._finish("start"), self.ready, self.ready))
        widths = [self.f_big.size(s[1])[0] + 56 for s in specs]
        x, y = (w - sum(widths) - 16 * (len(specs) - 1)) // 2, top + card_h + 28
        for (key, text, cb, active, enabled), bw in zip(specs, widths):
            self._button(surf, key, pygame.Rect(x, y, bw, 48), text, cb, enabled, active)
            x += bw + 16
        full = any(self.total(team) >= limit for team, limit in self.max.items())
        hint, col = (("En az 1 hırsız seç", t.state["loot"]) if not self.ready else
                     ("Polissiz maç: hırsızları kimse durdurmaz", t.state["loot"]) if not self.total(POLICE)
                     else ("Kadro dolu: eklemek için önce birini azalt  ·  Enter: başlat", t.dim) if full
                     else ("Enter: başlat", t.dim))
        txt = t.f.render(hint, True, col)
        surf.blit(txt, txt.get_rect(midtop=(w // 2, y + 60)))

    def _button(self, surf, key, rect, text, cb, enabled=True, active=False) -> None:
        b = Button(key, rect, text, cb, active, enabled)
        self.buttons.append(b)
        draw_button(surf, self.t, b, self.f_big)

    def _card(self, surf, r: pygame.Rect, team: str, label: str, row_h: int) -> None:
        t = self.t
        pygame.draw.rect(surf, t.panel, r, border_radius=10)
        pygame.draw.rect(surf, t.border, r, 1, border_radius=10)
        surf.blit(self.f_big.render(label, True, t.accent), (r.x + 20, r.y + 18))
        total, limit = self.total(team), self.max[team]
        txt = self.f_big.render(f"{total} / {limit}", True, t.state["loot"] if total >= limit else t.text)
        surf.blit(txt, txt.get_rect(topright=(r.right - 20, r.y + 18)))
        for i, (name, n) in enumerate(self.counts[team].items()):
            y = r.y + 64 + i * row_h
            pygame.draw.line(surf, t.border, (r.x + 12, y), (r.right - 12, y))
            icon = self.icons[team].copy()
            icon.set_alpha(255 if n else 90)
            surf.blit(icon, (r.x + 20, y + (row_h - 40) // 2))
            ctl = r.right - 20 - 136                     # [−]  n  [+]
            text_w = ctl - (r.x + 74) - 12
            surf.blit(self.f_big.render(fit(self.f_big, name, text_w), True, t.text if n else t.dim),
                      (r.x + 74, y + 10))
            surf.blit(t.f.render(fit(t.f, self.types[team][name].get("tanim", ""), text_w), True, t.dim),
                      (r.x + 74, y + 38))
            by = y + (row_h - 40) // 2
            self._button(surf, f"-{name}", pygame.Rect(ctl, by, 40, 40), "−",
                         lambda name=name: self.change(team, name, -1), n > 0)
            num = self.f_big.render(str(n), True, t.accent if n else t.dim)
            surf.blit(num, num.get_rect(center=(ctl + 68, by + 20)))
            self._button(surf, f"+{name}", pygame.Rect(ctl + 96, by, 40, 40), "+",
                         lambda name=name: self.change(team, name, +1), total < limit)
