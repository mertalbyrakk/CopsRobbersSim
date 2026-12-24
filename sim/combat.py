"""Çatışma, tutuklanma ve polisin yenilmesi (pygame yok).

Kurallar (tasarım dokümanı):
- Çatışma silahla yapılır, temas gerekmez. İki düşman birbirinin menzilindeyken başlar.
  Herkes sadece KENDİ menziline giren düşmana ateş eder; menzili uzun olan önce ateş açar.
- Birbirinin menzilindeki düşmanlar bir "çatışma kümesi" oluşturur. Kümede saniyede
  toplam damage_per_sec hasar dağıtılır; ateş eden X'in verdiği hasar
      damage_per_sec * G_X / (kümedeki bütün güçlerin toplamı)
  olur. Böylece aynı taraftaki güçler toplanır ve 1'e 1'de A'nın payı G_A/(G_A+G_B) olur.
- Menzilden çıkan çatışmadan kurtulur, ama çıkana kadar hasar alır.
- Canı biten kaybeder. Polis kazanırsa hırsız tutuklanır; hırsız kazanırsa polis yenilir.
- Can, son hasardan regen_delay_sec sonra yavaşça dolar.

- Düşmanlık: polis <-> (sivil olmayan) hırsız her zaman; hırsız <-> hırsız sadece biri
  saldırı ilan edince (world.hostile_pairs). Hırsız hırsıza ölünce ganimeti, anahtarları,
  silahı ve zırhı öldürene geçer (araba kalır).
- Pusu: gizli bekleyen (concealed) sadece conceal_dist içinden görülür ve vurulabilir.
  Gizliyken sadece kendi saldırı ilan ettiği hedefe ateş eder (yerini belli etmez).
  Gizliyken ilk ateşi açanın gücü ambush.duration_sec boyunca %bonus artar.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from . import robbery
from .agent import JAILED, DOWN, POLICE, THIEF
from .fmt import money

if TYPE_CHECKING:
    from .agent import Agent
    from .world import World


class Combat:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        t, p = cfg["thief"], cfg["police"]
        self.t_level = {int(k): float(v) for k, v in t["level_power"].items()}
        self.t_weapon = {int(k): float(v) for k, v in t["weapon_bonus"].items()}
        self.t_armor = {int(k): float(v) for k, v in t["armor_bonus"].items()}
        self.t_range = {int(k): float(v) for k, v in t["weapon_range"].items()}
        self.p_power = {int(k): float(v) for k, v in p["power"].items()}
        self.p_range = {int(k): float(v) for k, v in p["range"].items()}
        self.max_hp = float(cfg["max_hp"])
        self.shots: list[tuple[int, int]] = []     # son tick'te kim kime ateş etti (çizim için)
        self._pair_log: dict[frozenset, float] = {}
        self.now = 0.0
        self.conceal = float(cfg["ambush"]["conceal_dist"])

    # --- güç ve menzil -----------------------------------------------------
    def base_power(self, a: "Agent") -> float:
        if a.team == POLICE:
            return self.p_power[a.level]
        return self.t_level[a.level] + self.t_weapon[a.weapon_level] + self.t_armor[a.armor_level]

    def power(self, a: "Agent") -> float:
        g = self.base_power(a)
        if self.now < a.ambush_until:
            g *= 1.0 + self.cfg["ambush"]["bonus"]        # pusu: ilk saniyeler
        return g

    def range(self, a: "Agent") -> float:
        return self.p_range[a.level] if a.team == POLICE else self.t_range[a.weapon_level]

    def can_fight(self, a: "Agent") -> bool:
        return a.visible

    def hostile(self, world: "World", a: "Agent", b: "Agent") -> bool:
        if a.team == b.team:
            return frozenset((a.id, b.id)) in world.hostile_pairs   # 5. aşama: hırsız-hırsız
        thief = a if a.team == THIEF else b
        return not thief.civilian           # polis sivili tanımaz

    def predict_win(self, me: "Agent", allies: list["Agent"], enemies: list["Agent"]) -> float:
        """Kaba tahmin: (düşmanların ölme süresi) / (bizim ölme süremiz). >1 ise kazanırız."""
        g_me = sum(self.power(x) for x in [me] + allies)
        g_en = sum(self.power(x) for x in enemies)
        if g_en <= 0:
            return math.inf
        total = g_me + g_en
        dps = self.cfg["damage_per_sec"]
        my_dps = dps * g_me / total
        their_dps = dps * g_en / total
        their_hp = sum(max(0.0, x.hp) for x in enemies)
        my_hp = max(0.0, me.hp) + sum(max(0.0, x.hp) for x in allies)
        if their_hp <= 0:
            return math.inf
        return (my_hp / their_dps) / (their_hp / my_dps)

    # --- adım --------------------------------------------------------------
    def _disengage(self, world: "World") -> None:
        lim = self.cfg["thief_hostility"]["disengage_dist"]
        for pair in list(world.hostile_pairs):
            a, b = (world.agent(i) for i in pair)
            if not (a.visible and b.visible) or math.hypot(a.x - b.x, a.y - b.y) > lim:
                world.hostile_pairs.discard(pair)

    def step(self, world: "World", dt: float) -> None:
        now = world.time
        self.now = now
        if world.hostile_pairs:
            self._disengage(world)
        fighters = [a for a in world.agents if self.can_fight(a)]
        self.shots = []
        # 1) Kim kimin menzilinde?
        targets: dict[int, list[tuple[float, "Agent"]]] = {}
        parent = {a.id: a.id for a in fighters}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        # Her tick'te bütün çiftlere bakılır; ucuz elemeler (menzil dışı) önce yapılır
        reach = [self.range(a) for a in fighters]
        max_reach = max(reach, default=0.0)
        for i, a in enumerate(fighters):
            ra, ax, ay = reach[i], a.x, a.y
            for j in range(i + 1, len(fighters)):
                b = fighters[j]
                if abs(ax - b.x) > max_reach or abs(ay - b.y) > max_reach:
                    continue
                if not self.hostile(world, a, b):
                    continue
                d = math.hypot(ax - b.x, ay - b.y)
                rb = reach[j]
                a_sees_b = not b.concealed or d <= self.conceal     # gizliyi göremezsin
                b_sees_a = not a.concealed or d <= self.conceal
                # pusudaki ateşi kendisi seçer: sadece saldırı ilan ettiği hedefe ateş eder
                declared = frozenset((a.id, b.id)) in world.hostile_pairs
                if a.concealed and not declared:
                    a_sees_b = False
                if b.concealed and not declared:
                    b_sees_a = False
                if d <= ra and a_sees_b:
                    targets.setdefault(a.id, []).append((d, b))
                if d <= rb and b_sees_a:
                    targets.setdefault(b.id, []).append((d, a))
                if (d <= ra and a_sees_b) or (d <= rb and b_sees_a):
                    parent[find(a.id)] = find(b.id)
        if not targets:
            self._regen(world, fighters, dt)
            return

        # 2) Kümeler ve toplam güç
        clusters: dict[int, list["Agent"]] = {}
        for a in fighters:
            if a.id in targets or any(a.id == t.id for lst in targets.values() for _, t in lst):
                clusters.setdefault(find(a.id), []).append(a)
        dps = self.cfg["damage_per_sec"]
        damage: dict[int, float] = {}
        for members in clusters.values():
            total_power = sum(self.power(m) for m in members)
            if total_power <= 0:
                continue
            for m in members:
                m.combat_until = now + 1.0
                lst = targets.get(m.id)
                if not lst:
                    continue
                _, tgt = min(lst, key=lambda x: (x[0], x[1].id))   # en yakına ateş
                if m.concealed:
                    # gizliden ilk ateş: pusu bonusu, artık görünür
                    m.concealed = False
                    m.ambush_until = now + self.cfg["ambush"]["duration_sec"]
                    m.inv.ambushes += 1
                    world.note(m, f"Pusudan ateş: {tgt.name}")
                    world.log("ambush", f"PUSU: {m.name} gizlendiği yerden {tgt.name} üstüne "
                                        f"ateş açtı", m, broadcast=False)
                    total_power = sum(self.power(x) for x in members)
                dmg = dps * dt * self.power(m) / total_power
                damage[tgt.id] = damage.get(tgt.id, 0.0) + dmg
                tgt.dmg_from[m.id] = tgt.dmg_from.get(m.id, 0.0) + dmg
                self.shots.append((m.id, tgt.id))
            self._log_start(world, members)

        # 3) Hasarı uygula, kaybedenleri çöz
        for aid, dmg in damage.items():
            a = world.agent(aid)
            a.hp -= dmg
            a.last_hit = now
        for aid in sorted(damage):
            a = world.agent(aid)
            if a.hp <= 0 and a.visible:
                self._defeat(world, a)
        self._regen(world, fighters, dt)

    def _log_start(self, world, members) -> None:
        gap = self.cfg["combat_log_gap_sec"]
        key = frozenset(m.id for m in members)
        last = self._pair_log.get(key, -1e9)
        self._pair_log[key] = world.time
        if world.time - last > gap:
            police = [m.name for m in members if m.team == POLICE]
            thieves = [m.name for m in members if m.team == THIEF]
            if police:
                text = f"Çatışma: {', '.join(police)} ↔ {', '.join(thieves)}"
            else:
                text = f"Hırsızlar çatışıyor: {' ↔ '.join(thieves)}"
            world.log("combat", text, members[0])

    def _regen(self, world, fighters, dt) -> None:
        now = world.time
        rate, delay = self.cfg["regen_per_sec"], self.cfg["regen_delay_sec"]
        for a in fighters:
            if a.hp < self.max_hp and now - a.last_hit >= delay:
                a.hp = min(self.max_hp, a.hp + rate * dt)
                if a.hp >= self.max_hp:
                    a.dmg_from.clear()

    # --- sonuç -------------------------------------------------------------
    def _defeat(self, world: "World", loser: "Agent") -> None:
        if not loser.dmg_from:
            # hasarı verenler bu arada tutuklandı/öldü: kazanan yok, 1 canla kurtulur
            loser.hp = 1.0
            return
        winner_id = max(loser.dmg_from, key=lambda k: (loser.dmg_from[k], -k))
        winner = world.agent(winner_id)
        if loser.team == THIEF and winner.team == POLICE:
            arrest(world, loser, winner)
        elif loser.team == POLICE:
            police_defeated(world, loser, winner)
        else:
            kill(world, loser, winner)

    def reset_after_fight(self, a: "Agent") -> None:
        a.hp = self.max_hp
        a.dmg_from.clear()
        a.last_hit = -1e9
        a.combat_until = -1e9


def arrest(world: "World", thief: "Agent", cop: "Agent") -> None:
    """Tutuklama: taşınan her şey gider, yarısı polise para olarak geçer, anahtarlara
    el konur, hırsız karakolda hapis yatar, sonra sivil olarak devam eder."""
    cfg = world.combat.cfg["arrest"]
    inv = thief.inv
    robbery.cancel_activity(world, thief)
    carried = inv.goods + inv.cash
    reward = carried * cfg["police_share"]
    inv.lost_to_police += carried
    inv.goods_lost += inv.goods
    inv.cash_lost += inv.cash
    inv.goods = inv.cash = 0.0
    inv.combo = 0
    n_keys = len(inv.keys)
    if cfg["confiscate_keys"]:
        inv.keys_lost += n_keys
        inv.keys.clear()
    inv.arrested += 1
    cop.inv.banked += reward
    cop.inv.total_banked += reward
    cop.inv.arrest_income += reward
    cop.inv.arrests += 1
    world.economy.police_progress(world, cop)
    keys_txt = f", {n_keys} anahtara el konuldu" if n_keys and cfg["confiscate_keys"] else ""
    world.note(thief, f"Tutuklandı: {money(carried)} gitti" + (f", {n_keys} anahtar" if keys_txt else ""))
    world.note(cop, f"{thief.name} tutuklandı: +{money(reward)}")
    world.log("arrest", f"{thief.name} tutuklandı ({cop.name}): {money(carried)} ganimet gitti, "
                        f"polise {money(reward)}{keys_txt}", thief, value=reward, broadcast=True)
    karakol = world.graph.venue_by_name["Karakol"].node
    thief.place_at(world.graph, karakol)
    thief.state = JAILED
    thief.wait = cfg["jail_sec"] + world.economy.cfg["jail_sec_per_level"] * (thief.level - 1)
    thief.civilian = True                 # hapisten sivil olarak çıkar
    world.combat.reset_after_fight(thief)
    for o in world.agents:                # bu hırsızla ilgili hasar kayıtları kapansın
        o.dmg_from.pop(thief.id, None)
    world.radio.pop(thief.id, None)       # telsiz: dosya kapandı
    _end_hostility(world, thief)


def _end_hostility(world: "World", a: "Agent") -> None:
    for pair in [p for p in world.hostile_pairs if a.id in p]:
        world.hostile_pairs.discard(pair)


def kill(world: "World", victim: "Agent", killer: "Agent") -> None:
    """Hırsız hırsıza öldü: taşıdığı ganimet, anahtarlar, silah ve zırh öldürene geçer.
    Araba kalır. Ölen 3-4 sn sonra rastgele bir yerde sivil olarak doğar."""
    cfg = world.combat.cfg["death"]
    v, k = victim.inv, killer.inv
    robbery.cancel_activity(world, victim)
    goods, cash = v.goods, v.cash
    k.goods += goods
    k.cash += cash
    k.goods_income += goods
    k.cash_income += cash
    k.loot_taken += goods + cash
    v.goods_lost += goods
    v.cash_lost += cash
    v.goods = v.cash = 0.0
    v.combo = 0
    keys = list(v.keys)
    k.keys.extend(keys)
    v.keys_lost += len(keys)
    v.keys.clear()
    # ekipman: öldüren üst seviyeyi kullanabilir, ölen temel ekipmana döner
    took = []
    if victim.weapon_level > killer.weapon_level:
        killer.weapon_level = victim.weapon_level
        took.append("silah")
    if victim.armor_level > killer.armor_level:
        killer.armor_level = victim.armor_level
        took.append("zırh")
    lost = []
    if victim.weapon_level > 1:
        lost.append(f"Silah {victim.weapon_level}")
    if victim.armor_level > 0:
        lost.append(f"Zırh {victim.armor_level}")
    victim.weapon_level, victim.armor_level = 1, 0
    world.note(victim, f"Öldü ({killer.name}): {money(goods + cash)} gitti"
               + (f", {' ve '.join(lost)} kaybetti" if lost else ""))
    world.note(killer, f"{victim.name} öldürüldü: +{money(goods + cash)}")
    for t in took:
        world.note(killer, f"{t.capitalize()} {killer.weapon_level if t == 'silah' else killer.armor_level} aldı (ganimet)")
    v.deaths += 1
    k.kills += 1
    if cfg["killer_becomes_known_thief"]:
        killer.civilian = False
    extra = []
    if keys:
        extra.append(", ".join(x.label() for x in keys))
    if took:
        extra.append(" ve ".join(took))
    world.log("kill", f"{victim.name} öldürüldü (öldüren {killer.name}): {money(goods + cash)}"
                      + (f" + {'; '.join(extra)}" if extra else "") + " el değiştirdi", killer,
              value=goods + cash)
    _end_hostility(world, victim)
    for o in world.agents:
        o.dmg_from.pop(victim.id, None)
    victim.go_out(world.rng.uniform(*cfg["respawn_sec"]))
    victim.memory["dead"] = True


def police_defeated(world: "World", cop: "Agent", thief: "Agent") -> None:
    cfg = world.combat.cfg["police_defeated"]
    cop.inv.defeated += 1
    thief.inv.police_beaten += 1
    world.note(cop, f"Çatışmayı kaybetti ({thief.name})")
    world.note(thief, f"{cop.name} polisini yendi")
    world.log("police_down", f"{cop.name} çatışmayı kaybetti, {thief.name} kurtuldu", thief,
              broadcast=True)
    karakol = world.graph.venue_by_name["Karakol"].node
    cop.place_at(world.graph, karakol)
    cop.state = DOWN
    cop.wait = cfg["down_sec"]
    cop.activity = None
    world.combat.reset_after_fight(cop)
    for o in world.agents:
        o.dmg_from.pop(cop.id, None)
    _end_hostility(world, cop)
