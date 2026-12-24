"""Kontrolcüler: boşta kalan karakterin ne yapacağına karar verir.

Bunlar GEÇİCİ test davranışlarıdır. 3. aşamada hırsız yapay zekası, 4. aşamada
polis yapay zekası aynı arayüzle (on_idle) bunların yerine geçecek.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import robbery
from .inventory import LEGENDARY, RARE

if TYPE_CHECKING:
    from .agent import Agent
    from .world import World


class Controller:
    def on_idle(self, world: "World", agent: "Agent") -> None:  # pragma: no cover
        """Karakter boşta (IDLE) kaldığında çağrılır: bir şey başlatmalı ya da beklemeli."""
        raise NotImplementedError

    def on_tick(self, world: "World", agent: "Agent") -> None:
        """Boşta olmayan karakter için her tick çağrılır (yeniden düşünme, kaçma)."""

    def on_arrive(self, world: "World", agent: "Agent", intent: str | None) -> bool:
        """Dünyanın bilmediği bir niyetle hedefe varınca çağrılır. İşlediyse True."""
        return False


class WanderController(Controller):
    """1. aşamadaki gibi rastgele mekanlar arasında gidip gelir."""

    def on_idle(self, world, agent):
        candidates = [n for n in world.target_nodes if n != world.plan_from(agent)]
        world.rng.shuffle(candidates)
        for goal in candidates:
            if world.go_to(agent, goal, "wander"):
                return
        agent.wait_for(1.0)


class TestThiefController(Controller):
    """Basit hırsız: anahtar varsa kullanır, rastgele soyar, birkaç soyguntan sonra
    satar, parayla çıkışa gider. Kurallar düzgün çalışıyor mu görmek için."""

    def on_idle(self, world, agent):
        inv, m, rng = agent.inv, agent.memory, world.rng
        tcfg = world.cfg["test_thief"]
        if "sell_after" not in m:
            m["sell_after"] = rng.randint(*tcfg["sell_after_combo"])
        g = world.graph

        def go_nearest(venue_names, intent):
            nodes = [g.venue_by_name[n].node for n in venue_names]
            found = world.nearest(agent, nodes)
            if found:
                world.follow(agent, found[1], intent)
                return True
            return False

        # 1) Legendary key -> banka / galeri
        if inv.has_key(LEGENDARY):
            ok = [n for n in world.rules.legendary_venues if robbery.can_rob(world, agent, n)[0]]
            if ok and go_nearest(ok, "rob"):
                return
        # 2) Rare key -> o mekanın kasası
        vaults = sorted({k.venue for k in inv.keys if k.kind == RARE})
        if vaults and go_nearest(vaults, "vault"):
            return
        # 3) Yeterince soygun biriktiyse sat
        if inv.goods > 0 and inv.combo >= m["sell_after"]:
            if go_nearest([v.name for v in g.venues if v.tur == "satis"], "sell"):
                m.pop("sell_after", None)
                return
        # 4) Sadece para kaldıysa çıkışa git
        if inv.cash > 0 and inv.goods <= 0:
            found = world.nearest(agent, world.exit_nodes)
            if found:
                world.follow(agent, found[1], "exit")
                return
        # 5) Soyulabilir rastgele bir mekan
        options = [n for n in world.rules.small_venues if robbery.can_rob(world, agent, n)[0]]
        rng.shuffle(options)
        for name in options:
            if world.go_to(agent, g.venue_by_name[name].node, "rob"):
                return
        # 6) Soyacak yer yoksa elindekini sat
        if inv.goods > 0 and go_nearest([v.name for v in g.venues if v.tur == "satis"], "sell"):
            m.pop("sell_after", None)
            return
        agent.wait_for(tcfg["retry_sec"])
