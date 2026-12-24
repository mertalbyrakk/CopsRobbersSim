"""Ekonomi: hırsızın level/ekipman alışverişi ve polisin level atlaması (pygame yok).

- Sadece güvene alınmış (banked) para harcanır; alışveriş haritadan çıkınca yapılır.
- Level atlamak bir satın almadır. Level 3 en üst leveldir.
- Hırsız kendi levelinden yüksek ekipman SATIN ALAMAZ (öldürdüğünden alabilir).
- Araba kalıcıdır, hızı araba belirler.
- Kazanma ölçütü total_banked'dir: harcanan para da dahil.
- Polis para harcamaz: tutuklama kazancı eşikleri geçince level atlar, ekipmanı o levele çıkar.

Ne alınacağına kişilik karar verir (bkz. config/economy.json -> shopping).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .fmt import money

if TYPE_CHECKING:
    from .agent import Agent
    from .world import World

ITEM_NAMES = {"level": "Level", "weapon": "Silah", "armor": "Zırh", "car": "Araba"}
ATTR = {"weapon": "weapon_level", "armor": "armor_level", "car": "car_level"}


@dataclass
class Purchase:
    kind: str       # level | weapon | armor | car
    level: int
    price: float
    score: float

    def label(self) -> str:
        return f"{ITEM_NAMES[self.kind]} {self.level}"


class Economy:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.max_level = int(cfg["max_level"])
        self.prices = {k: {int(l): float(p) for l, p in v.items()}
                       for k, v in cfg["thief_prices"].items() if not k.startswith("_")}
        self.police_thresholds = {int(l): float(v) for l, v in cfg["police_levels"]["thresholds"].items()}

    # --- hırsız alışverişi ------------------------------------------------
    def options(self, world: "World", a: "Agent") -> list[Purchase]:
        """Şu an alınabilir (parası yeten, kurala uyan) her şey, puanıyla."""
        sc = self.cfg["shopping"]
        p = a.personality
        cb = world.combat
        mv = world.cfg["movement"]["car_speed"]["thief"]
        w_combat = sc["combat_base"] + sc["combat_aggression_w"] * p.aggression
        w_speed = sc["speed_base"] + sc["speed_fear_w"] * (1.0 - p.risk_tolerance)
        power = cb.base_power(a)
        rng = cb.range(a)
        money_ = a.inv.banked
        out: list[Purchase] = []

        def gain_of(kind, new_level):
            if kind == "weapon":
                dp = cb.t_weapon[new_level] - cb.t_weapon[a.weapon_level]
                dr = cb.t_range[new_level] - rng
                return w_combat * dp / power + sc["range_w"] * w_combat * dr / rng
            if kind == "armor":
                dp = cb.t_armor[new_level] - cb.t_armor[a.armor_level]
                return w_combat * dp / power
            if kind == "car":
                old, new = float(mv[str(a.car_level)]), float(mv[str(new_level)])
                return w_speed * sc["speed_scale"] * (new - old) / old
            return 0.0

        # ekipman: kendi levelini geçemez
        for kind in ("weapon", "armor", "car"):
            cur = getattr(a, ATTR[kind])
            for lvl, price in sorted(self.prices[kind].items()):
                if cur < lvl <= a.level and price <= money_:
                    g = gain_of(kind, lvl)
                    if g > 0:
                        out.append(Purchase(kind, lvl, price, g / price * 1e5))
        # level
        nxt = a.level + 1
        if nxt <= self.max_level and self.prices["level"].get(nxt, float("inf")) <= money_:
            price = self.prices["level"][nxt]
            dp = cb.t_level[nxt] - cb.t_level[a.level]
            # yeni levelin açtığı ekipman potansiyeli
            unlock = max(gain_of("weapon", nxt) if a.weapon_level < nxt else 0.0,
                         gain_of("armor", nxt) if a.armor_level < nxt else 0.0,
                         gain_of("car", nxt) if a.car_level < nxt else 0.0)
            g = w_combat * dp / power + sc["unlock_w"] * (0.5 + p.patience) * unlock
            out.append(Purchase("level", nxt, price, g / price * 1e5))
        out.sort(key=lambda x: (-x.score, x.kind))
        return out

    def _saving_for_level(self, a: "Agent", purchase: Purchase) -> bool:
        sv = self.cfg["shopping"]["save_for_level"]
        nxt = a.level + 1
        if purchase.kind == "level" or nxt > self.max_level:
            return False
        price = self.prices["level"].get(nxt)
        if price is None or a.inv.banked >= price:
            return False
        return (a.personality.patience >= sv["min_patience"]
                and a.inv.banked >= sv["min_fraction"] * price)

    def shop(self, world: "World", a: "Agent") -> list[Purchase]:
        """Haritanın dışında alışveriş. Alınanları döner ve olay günlüğüne yazar."""
        bought: list[Purchase] = []
        sc = self.cfg["shopping"]
        while True:
            rich = sc["rich_fraction"] * a.inv.banked
            opts = [o for o in self.options(world, a)
                    if (o.score >= sc["min_score"] or o.price <= rich)
                    and not self._saving_for_level(a, o)]
            if not opts:
                break
            o = opts[0]
            self._apply(world, a, o)
            bought.append(o)
        if bought:
            world.log("shop", f"{a.name} alışveriş: {', '.join(b.label() for b in bought)} "
                              f"({money(sum(b.price for b in bought))}), kalan {money(a.inv.banked)}",
                      a, value=sum(b.price for b in bought))
        return bought

    def _apply(self, world: "World", a: "Agent", o: Purchase) -> None:
        inv = a.inv
        inv.banked -= o.price
        inv.spent += o.price
        inv.purchases.append((round(world.time, 1), o.kind, o.level, o.price))
        if o.kind == "level":
            a.level = o.level
            inv.level_times[o.level] = world.time
            if o.level == 2:
                world.records.setdefault("first_level2", (a.name, world.time))
            if o.level == self.max_level and "first_max_level" not in world.records:
                world.records["first_max_level"] = (a.name, world.time)
            world.log("level_up", f"{a.name} level {o.level} oldu!", a, broadcast=True)
            world.note(a, f"Level {o.level} oldu ({money(o.price)})")
        else:
            setattr(a, ATTR[o.kind], o.level)
            world.note(a, f"{ITEM_NAMES[o.kind]} {o.level} aldı ({money(o.price)})")
            if o.kind == "car":
                world.apply_car(a)

    # --- polis --------------------------------------------------------------
    def police_progress(self, world: "World", cop: "Agent") -> None:
        """Tutuklama kazancı eşikleri geçtiyse polis level atlar (ekipmanı o levele çıkar)."""
        while cop.level < self.max_level:
            need = self.police_thresholds.get(cop.level + 1)
            if need is None or cop.inv.arrest_income < need:
                break
            cop.level += 1
            cop.weapon_level = cop.armor_level = cop.car_level = cop.level
            world.apply_car(cop)
            cop.inv.level_times[cop.level] = world.time
            world.note(cop, f"Level {cop.level} oldu, ekipman {cop.level}'e çıktı")
            world.log("level_up", f"{cop.name} level {cop.level} oldu (silah, zırh ve araba "
                                  f"yükseldi)", cop, broadcast=True)
