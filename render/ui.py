"""Bilgi panelleri: yardım, köprüler, sıralama, seçim bilgisi, olay günlüğü."""
from __future__ import annotations

import pygame

from sim.agent import ACTING, DOWN, JAILED, MOVING, OUT, POLICE, THIEF, WAITING, Agent
from sim.economy import ITEM_NAMES
from sim.fmt import money
from sim.graph import Venue
from sim.world import World

from .map_view import TUR_LABEL

ADA = {"sol": "Sol ada", "orta": "Orta ada", "sag": "Sağ ada", None: "—"}
INTENT = {"rob": "soymaya", "vault": "kasayı açmaya", "sell": "satmaya", "exit": "çıkmaya",
          "wander": "gezmeye", "flee": "kaçmaya", "chase": "kovalamaya", "hold": "çıkışı tutmaya",
          "alarm": "alarma", "intercept": "önünü kesmeye", "patrol": "devriyeye",
          "heal": "iyileşmeye", None: "—"}
ACT = {"rob": "soyuyor", "vault": "kasa açıyor", "sell": "satıyor"}
LOG_LINES = 9
LOG_CHARS = 78


def readable(col, amount: float = 0.35):
    """Koyu panel üstünde okunur olsun diye rengi beyaza doğru açar (tonu korur)."""
    return tuple(round(c + (255 - c) * amount) for c in col)


def _clock(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


class UI:
    def __init__(self, cfg: dict, font: pygame.font.Font):
        c = cfg["colors"]
        self.bg = tuple(c["panel_bg"])
        self.text = tuple(c["panel_text"])
        self.accent = tuple(c["panel_accent"])
        self.closed_col = tuple(c["edge_bridge_closed"])
        self.thief_col = tuple(c["thief"])
        self.highlight = tuple(c["log_highlight"])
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

    # --- paneller -------------------------------------------------------
    def draw_help(self, surf, world: World, paused: bool, speed: float, show_graph: bool, fps: float,
                  full: bool = False):
        state = "DURAKLATILDI" if paused else f"Hız x{speed:g}"
        lines = [(f"Süre {_clock(world.time)}   {state}   {fps:3.0f} fps   H yardım", self.accent)]
        if full:
            lines += [
                ("G graf  L isimler  E günlük  B tüm köprüler  1/2/3 tek köprü", None),
                ("Boşluk duraklat  -/= hız  R görünümü sıfırla", None),
                ("Tekerlek zoom  sürükle kaydır  tıkla seç  Esc seçimi bırak", None),
                ("Halka: pembe soygun, altın kasa, yeşil satış, kırmızı banka/galeri", None),
                ("Soluk ikon = sivil hırsız, altın rozet = ganimet taşıyor", None),
                ("Kesik çizgi = atış (ateş edenin renginde), üstte can çubuğu", None),
                ("Soluk ikon + kesik çember = pusuda gizli hırsız", None),
                (f"Graf katmanı: {'açık' if show_graph else 'kapalı'}", None),
            ]
        self.panel(surf, lines, "topleft")

    def draw_right_column(self, surf, world: World, color_of=None):
        lines = [("Köprüler", self.accent)]
        for i, g in enumerate(world.graph.bridges, 1):
            lines.append((f"{i}  {g.name}: {'KAPALI' if g.closed else 'açık'}",
                          self.closed_col if g.closed else None))
        r = self.panel(surf, lines, "topright")

        board = [("Sıralama (güvene alınan)", self.accent)]
        for i, a in enumerate(world.leaderboard(), 1):
            extra = f"  anahtar {len(a.inv.keys)}" if a.inv.keys else ""
            if a.inv.kills or a.inv.deaths:
                extra += f"  Ö/Ö {a.inv.kills}/{a.inv.deaths}"
            state = {OUT: " (dışarıda)", JAILED: " (hapiste)"}.get(a.state, "")
            board.append((f"{i}. {a.name:9s} L{a.level} {money(a.inv.total_banked):>11s}  "
                          f"taşınan {money(a.inv.carried_value)}{extra}{state}",
                          readable(color_of(a)) if color_of else None))
        if world.alarms:
            for v, aid in world.alarms.items():
                board.append((f"ALARM: {v} — {world.agent(aid).name}", self.alarm_col))
        rec = world.records.get("first_max_level")
        if rec:
            board.append((f"REKOR: level 3'e ilk ulaşan {rec[0]} ({_clock(rec[1])})", self.highlight))
        r2 = self.panel(surf, board, "topright", (r.right, r.bottom + 8))

        cops = sorted((a for a in world.agents if a.team == POLICE),
                      key=lambda a: (-a.inv.arrest_income, a.id))
        pboard = [("Polisler (level, tutuklama, kazanç)", self.accent)]
        for a in cops:
            state = " (karakolda)" if a.state == DOWN else ""
            pboard.append((f"{a.name:14s} L{a.level} {a.inv.arrests:3d}  {money(a.inv.arrest_income):>10s}{state}",
                           readable(color_of(a)) if color_of else None))
        self.panel(surf, pboard, "topright", (r2.right, r2.bottom + 8))

    def draw_log(self, surf, world: World):
        events = list(world.events)[-LOG_LINES:]
        lines = [("Olay günlüğü", self.accent)]
        for e in events:
            t = f"{_clock(e.time)}  {e.text}"
            if len(t) > LOG_CHARS:
                t = t[:LOG_CHARS - 1] + "…"
            col = self.alarm_col if e.kind in ("alarm", "kill", "ambush") else (
                self.highlight if e.broadcast or e.kind in ("exit", "vault_done", "shop") else None)
            lines.append((t, col))
        if len(lines) == 1:
            lines.append(("(henüz olay yok)", None))
        self.panel(surf, lines, "bottomright")

    def draw_selection(self, surf, world: World, agent: Agent | None, venue: Venue | None,
                       agent_color=None):
        if agent is not None:
            lines = self._agent_lines(world, agent)
            if agent_color is not None:
                lines[0] = (lines[0][0], readable(agent_color))   # başlık halka renginde
            self.panel(surf, lines, "bottomleft")
        elif venue is not None:
            self.panel(surf, self._venue_lines(world, venue), "bottomleft")

    # --- içerik ---------------------------------------------------------
    def _agent_lines(self, world: World, a: Agent):
        g = world.graph
        if a.state == ACTING:
            state = f"{a.activity.venue} {ACT[a.activity.kind]} (%{a.activity.progress * 100:.0f})"
        elif a.state == MOVING:
            goal = g.venue_by_node.get(a.goal)
            kind = g.nodes[a.goal].kind if a.goal is not None else None
            where = goal.name if goal else {"cikis": "çıkış", "kavsak": "kavşak", "uc": "yol ucu",
                                             "baglanti": "yol"}.get(kind, "?")
            state = f"{where} → {INTENT.get(a.intent, a.intent)} gidiyor"
        elif a.state == WAITING:
            state = f"bekliyor ({a.wait:.1f} sn)"
        elif a.state == OUT:
            state = f"harita dışında ({a.wait:.1f} sn)"
        elif a.state == JAILED:
            state = f"HAPİSTE ({a.wait:.1f} sn)"
        elif a.state == DOWN:
            state = f"yenildi, karakolda ({a.wait:.1f} sn)"
        else:
            state = "karar veriyor"
        lines = [(a.name, self.accent),
                 (f"Takım: {'Hırsız' if a.team == THIEF else 'Polis'}"
                  + (f"   ({'sivil' if a.civilian else 'hırsız olarak biliniyor'})" if a.team == THIEF else ""),
                  None),
                 (f"Durum: {state}", None),
                 (f"Can: {a.hp:.0f}/{world.combat.max_hp:.0f}   Güç: {world.combat.power(a):.0f}   "
                  f"Menzil: {world.combat.range(a):.0f}"
                  + ("   ÇATIŞMADA" if a.in_combat(world.time) else ""),
                  self.alarm_col if a.in_combat(world.time) else None)]
        if a.personality is not None:
            lines.append((f"Kişilik: {a.personality.type_name}  ({a.personality.short()})", None))
        if a.team == THIEF:
            inv = a.inv
            bonus = world.rules.combo_bonus(inv.combo)
            nxt_price = world.economy.prices["level"].get(a.level + 1)
            lines += [
                (f"Eşya: {money(inv.goods)}   Para: {money(inv.cash)}", None),
                ((f"Sonraki level: {money(nxt_price)}" if nxt_price else "En üst level")
                 + (f"   alımlar: {', '.join(f'{ITEM_NAMES[k]} {l}' for _, k, l, _ in inv.purchases)}"
                    if inv.purchases else ""), None),
                (f"Güvende: {money(inv.total_banked)} toplam  ·  harcanabilir {money(inv.banked)}"
                 f"  ·  harcanan {money(inv.spent)}", None),
                (f"Kombo: {inv.combo} soygun (+%{bonus * 100:.0f} satış bonusu)", None),
                (f"Anahtarlar: {', '.join(k.label() for k in inv.keys) or '—'}", None),
                (f"Soygun {inv.robberies}  yarım {inv.aborted}  kasa {inv.vaults}  "
                 f"banka/galeri {inv.legendary_robberies}  satış {inv.sales}", None),
                (f"Tutuklandı {inv.arrested}  polis yendi {inv.police_beaten}  "
                 f"kaybettiği {money(inv.goods_lost + inv.cash_lost)}", None),
                (f"Öldürdü {inv.kills}  öldü {inv.deaths}  pusu {inv.ambushes}  "
                 f"öldürerek aldığı {money(inv.loot_taken)}", None),
            ]
            if a.concealed:
                lines.insert(3, ("PUSUDA GİZLİ (sadece çok yakından görülür)", self.highlight))
            foes = [world.agent(next(iter(p - {a.id}))).name for p in world.hostile_pairs if a.id in p]
            if foes:
                lines.insert(3, (f"Çatıştığı hırsız: {', '.join(foes)}", self.alarm_col))
        else:
            inv = a.inv
            intel = len(world.radio)
            nxt = world.economy.police_thresholds.get(a.level + 1)
            lines += [(f"Tutuklama {inv.arrests}  kazanç {money(inv.arrest_income)}  "
                       f"yenildi {inv.defeated}", None),
                      (f"Sonraki level: {money(nxt)} kazançta" if nxt else "En üst level", None),
                      (f"Telsizde {intel} hırsız kaydı", None)]
        plan = a.memory.get("plan_label")
        if plan:
            lines.append((f"Plan: {plan}", self.accent))
        opts = a.memory.get("options")
        if opts:
            lines.append(("Seçenek puanları (son düşünme):", None))
            for label, score in opts[:4]:
                lines.append((f"   {score:8.1f}  {label}", None))
        return lines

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
