"""Soygun, kasa, legendary soygun, satış ve haritadan çıkış (pygame yok).

Bu modül kuralları uygular; KİMİN ne zaman ne yapacağına kontrolcüler karar verir.
Bütün fonksiyonlar World üzerinde çalışır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .fmt import money
from .inventory import LEGENDARY, RARE, Key

if TYPE_CHECKING:
    from .agent import Agent
    from .world import World

ROB, VAULT, SELL = "rob", "vault", "sell"


@dataclass
class Activity:
    kind: str                 # ROB | VAULT | SELL
    venue: str
    duration: float
    elapsed: float = 0.0
    data: dict = field(default_factory=dict)

    @property
    def progress(self) -> float:
        return 1.0 if self.duration <= 0 else min(1.0, self.elapsed / self.duration)


def _venue_of(world: "World", agent: "Agent"):
    """Ajan bir mekan düğümünde duruyorsa o mekanı döner."""
    if agent.edge is not None:
        return None
    return world.graph.venue_by_node.get(agent.node)


def _pay(world: "World", agent: "Agent", payout_key: str, amount: float) -> None:
    kind = world.rules.cfg["payout"][payout_key]
    if kind == "goods":
        agent.inv.goods += amount
        agent.inv.goods_income += amount
    else:
        agent.inv.cash += amount
        agent.inv.cash_income += amount


# --- uygunluk -----------------------------------------------------------
def can_rob(world: "World", agent: "Agent", venue_name: str) -> tuple[bool, str]:
    spec = world.rules.specs.get(venue_name)
    if spec is None:
        return False, "soyulamaz"
    if spec.requires_legendary and not agent.inv.has_key(LEGENDARY):
        return False, "legendary key gerekli"
    st = world.venue_states[venue_name]
    if world.rules.cfg["one_robber_at_a_time"] and st.robber is not None and st.robber != agent.id:
        return False, "başkası soyuyor"
    left = world.rules.cooldown_left(st, agent.id, world.time)
    if left > 0:
        return False, f"bekleme {left:.0f} sn"
    return True, ""


def can_open_vault(world: "World", agent: "Agent", venue_name: str) -> tuple[bool, str]:
    spec = world.rules.specs.get(venue_name)
    if spec is None or not spec.has_vault:
        return False, "kasa yok"
    if not agent.inv.has_key(RARE, venue_name):
        return False, "bu kasanın anahtarı yok"
    return True, ""


# --- başlatma -----------------------------------------------------------
def start_robbery(world: "World", agent: "Agent") -> bool:
    v = _venue_of(world, agent)
    if v is None or not can_rob(world, agent, v.name)[0]:
        return False
    spec = world.rules.specs[v.name]
    st = world.venue_states[v.name]
    st.robber = agent.id
    agent.civilian = False
    act = Activity(ROB, v.name, spec.rob_sec)
    if spec.requires_legendary:
        key = agent.inv.has_key(LEGENDARY)
        agent.inv.keys.remove(key)
        act.data["legendary"] = True
        world.alarms[v.name] = agent.id
        agent.inv.legendary_tries[v.name] = agent.inv.legendary_tries.get(v.name, 0) + 1
        world.log("alarm", f"ALARM: {agent.name} {v.name} soygununa başladı!", agent, v.name,
                  broadcast=True)
    else:
        world.log("rob_start", f"{agent.name} {v.name} soygununa başladı", agent, v.name)
    agent.start_activity(act)
    return True


def start_vault(world: "World", agent: "Agent") -> bool:
    v = _venue_of(world, agent)
    if v is None or not can_open_vault(world, agent, v.name)[0]:
        return False
    spec = world.rules.specs[v.name]
    agent.inv.keys.remove(agent.inv.has_key(RARE, v.name))   # anahtar kasada kullanılır
    agent.civilian = False
    world.log("vault_start", f"{agent.name} {v.name} kasasını açıyor", agent, v.name)
    agent.start_activity(Activity(VAULT, v.name, spec.vault_sec))
    return True


def start_sell(world: "World", agent: "Agent") -> bool:
    v = _venue_of(world, agent)
    if v is None or v.tur != "satis" or agent.inv.goods <= 0:
        return False
    agent.start_activity(Activity(SELL, v.name, world.rules.cfg["sell_sec"]))
    return True


# --- bitirme ------------------------------------------------------------
def _record_robbed(world: "World", agent: "Agent", venue: str) -> None:
    st = world.venue_states[venue]
    st.last_robbed_at = world.time
    st.last_by[agent.id] = world.time
    st.recent.append(world.time)
    if st.robber == agent.id:
        st.robber = None


def finish_activity(world: "World", agent: "Agent") -> None:
    act = agent.activity
    agent.activity = None
    agent.state = "idle"
    if act.kind == ROB:
        _finish_robbery(world, agent, act)
    elif act.kind == VAULT:
        _finish_vault(world, agent, act)
    elif act.kind == SELL:
        _finish_sell(world, agent, act)


def _finish_robbery(world, agent, act: Activity) -> None:
    rules, inv = world.rules, agent.inv
    spec = rules.specs[act.venue]
    st = world.venue_states[act.venue]
    loot = spec.loot * rules.heat_factor(st, world.time)
    _record_robbed(world, agent, act.venue)
    inv.robberies += 1
    if act.data.get("legendary"):
        world.alarms.pop(act.venue, None)
        _pay(world, agent, "legendary", loot)
        inv.legendary_robberies += 1
        inv.legendary_wins[act.venue] = inv.legendary_wins.get(act.venue, 0) + 1
        world.records.setdefault("first_legendary", (agent.name, act.venue, world.time))
        if rules.cfg["combo_counts"]["legendary"]:
            inv.combo += 1
        world.log("legendary_done", f"{agent.name} {act.venue} soygununu bitirdi: {money(loot)}",
                  agent, act.venue, value=loot, broadcast=True)
        world.note(agent, f"{act.venue} soydu: +{money(loot)}")
        return
    _pay(world, agent, "small_venue", loot)
    inv.combo += 1
    text = f"{agent.name} {act.venue} soydu: {money(loot)} (kombo {inv.combo})"
    if world.rng.random() < spec.rare_key_p:
        choices = [n for n in rules.vault_venues if n != act.venue]
        key = Key(RARE, world.rng.choice(choices))
        inv.keys.append(key)
        inv.keys_found += 1
        text += f", {key.label()} buldu"
        world.note(agent, f"{key.label()} buldu")
    world.log("rob_done", text, agent, act.venue, value=loot)
    world.note(agent, f"{act.venue} soydu: +{money(loot)} (kombo {inv.combo})")


def _finish_vault(world, agent, act: Activity) -> None:
    rules, inv = world.rules, agent.inv
    spec = rules.specs[act.venue]
    _pay(world, agent, "vault", spec.vault_cash)
    inv.vaults += 1
    if rules.cfg["combo_counts"]["vault"]:
        inv.combo += 1
    text = f"{agent.name} {act.venue} kasasını açtı: {money(spec.vault_cash)}"
    if world.rng.random() < spec.vault_legendary_p:
        inv.keys.append(Key(LEGENDARY))
        inv.keys_found += 1
        text += ", LEGENDARY KEY buldu"
        world.note(agent, "Legendary key buldu")
    world.log("vault_done", text, agent, act.venue, value=spec.vault_cash)
    world.note(agent, f"{act.venue} kasası: +{money(spec.vault_cash)}")


def _finish_sell(world, agent, act: Activity) -> None:
    inv = agent.inv
    bonus = world.rules.combo_bonus(inv.combo)
    value = inv.goods * (1.0 + bonus)
    inv.cash += value
    inv.cash_income += value
    inv.goods_sold += inv.goods
    inv.sold_value += value
    inv.sales += 1
    world.log("sell", f"{agent.name} {act.venue} noktasında {money(inv.goods)} eşya sattı "
                      f"(kombo {inv.combo}, +%{bonus * 100:.0f}) = {money(value)}",
              agent, act.venue, value=value)
    world.note(agent, f"Sattı: {money(value)} (kombo {inv.combo})")
    inv.goods = 0.0
    inv.combo = 0


# --- yarıda bırakma -----------------------------------------------------
def abort_activity(world: "World", agent: "Agent", reason: str = "") -> None:
    """Soygunu/kasayı/satışı yarıda keser. O ana kadar toplanan ganimet kalır."""
    act = agent.activity
    if act is None:
        return
    agent.activity = None
    agent.state = "idle"
    ab = world.rules.cfg["abort"]
    spec = world.rules.specs.get(act.venue)
    frac = act.progress
    gained = 0.0
    if act.kind == ROB:
        st = world.venue_states[act.venue]
        if ab["keep_partial_loot"]:
            gained = spec.loot * world.rules.heat_factor(st, world.time) * frac
            _pay(world, agent, "legendary" if act.data.get("legendary") else "small_venue", gained)
        if ab["apply_cooldowns"]:
            _record_robbed(world, agent, act.venue)
        elif st.robber == agent.id:
            st.robber = None
        if ab["counts_for_combo"]:
            agent.inv.combo += 1
        world.alarms.pop(act.venue, None)
        agent.inv.aborted += 1
    elif act.kind == VAULT and ab["keep_partial_loot"]:
        gained = spec.vault_cash * frac
        _pay(world, agent, "vault", gained)
    world.log("abort", f"{agent.name} {act.venue} işini yarıda bıraktı ({frac * 100:.0f}%, "
                       f"{money(gained)}){' — ' + reason if reason else ''}", agent, act.venue,
              value=gained)
    world.note(agent, f"{act.venue} yarıda kaldı ({money(gained)})")


def cancel_activity(world: "World", agent: "Agent") -> None:
    """İşi ganimet vermeden iptal eder (tutuklanma/ölüm anında). Mekanı serbest bırakır."""
    act = agent.activity
    if act is None:
        return
    agent.activity = None
    if act.kind == ROB:
        st = world.venue_states[act.venue]
        if world.rules.cfg["abort"]["apply_cooldowns"]:
            _record_robbed(world, agent, act.venue)
        elif st.robber == agent.id:
            st.robber = None
        world.alarms.pop(act.venue, None)
        agent.inv.aborted += 1


# --- çıkış --------------------------------------------------------------
def exit_map(world: "World", agent: "Agent") -> bool:
    """Ajan bir çıkış düğümündeyse parasını güvene alıp haritadan çıkar."""
    if agent.edge is not None or world.graph.nodes[agent.node].kind != "cikis":
        return False
    ex = world.rules.cfg["exit"]
    inv = agent.inv
    banked = inv.cash
    inv.banked += banked
    inv.total_banked += banked
    inv.cash = 0.0
    if not ex["keep_unsold_goods"]:
        inv.goods_lost += inv.goods
        inv.goods = 0.0
        inv.combo = 0
    if not ex["keep_keys"]:
        inv.keys.clear()
    world.note(agent, f"Çıkış: {money(banked)} güvende")
    world.log("exit", f"{agent.name} haritadan çıktı, {money(banked)} güvende "
                      f"(toplam {money(inv.total_banked)})", agent, None, value=banked)
    best = world.records.get("biggest_exit")
    if banked > 0 and (best is None or banked > best[1]):
        world.records["biggest_exit"] = (agent.name, banked, world.time)
    world.economy.shop(world, agent)           # alışveriş haritanın dışında
    agent.go_out(world.rng.uniform(*ex["out_of_map_sec"]))
    return True
