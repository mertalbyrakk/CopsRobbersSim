"""Polis yapay zekası: fayda tabanlı, takım halinde (telsiz). pygame yok.

Seçenekler: hırsız kovalamak, alarma koşmak, kovalanan hırsızın önünü köprüde kesmek,
çıkış tutmak, devriye gezmek, yaralıyken karakolda iyileşmek. Puanlar "beklenen $ / sn"
cinsindendir: polis tutukladığı hırsızın güvene alınmamış ganimetinin yarısını kazanır.

Bilgi: Polis ganimeti göremez. Davranıştan tahmin eder (soyarken görmek, kasa açarken
görmek, banka/galeri alarmı, çıkışa yakın koşmak). Bir polisin gördüğünü telsizle
bütün polisler bilir (world.radio). Sivil görünen hırsızı tanımaz.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .agent import ACTING, MOVING, OFF_MAP_STATES, POLICE, WAITING
from .config import load_config
from .controllers import Controller
from .personality import own
from .senses import SEEN_THIEF, perceive


@dataclass
class Intel:
    """Telsizdeki bir hırsız kaydı."""
    thief: int
    x: float
    y: float
    t: float
    node: int
    next_node: int | None
    suspicion: float = 0.0
    seen_jobs: set = field(default_factory=set)
    rushing: bool = False


@dataclass
class PoliceOption:
    kind: str            # chase | alarm | intercept | hold | patrol | heal
    target: object       # hırsız id, mekan adı ya da düğüm
    node: int
    score: float
    label: str

    @property
    def key(self):
        return (self.kind, self.target)


class PoliceAI(Controller):
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or load_config("ai_police")

    # =================================================================
    # Arayüz
    # =================================================================
    def on_idle(self, world, p):
        self._sense(world, p)
        self._think(world, p, replanning=False)

    def on_tick(self, world, p):
        if p.state in OFF_MAP_STATES:
            return
        m, now = p.memory, world.time
        if now >= m.get("next_alert", 0.0):
            m["next_alert"] = now + self.cfg["alert_interval_sec"]
            self._sense(world, p)
        plan = m.get("plan")
        if plan and plan[0] == "chase" and now >= m.get("next_chase", 0.0):
            m["next_chase"] = now + self.cfg["chase_replan_sec"]
            if not self._steer_chase(world, p, plan[1]):
                self._think(world, p, replanning=False)
                return
        if p.state in (MOVING, WAITING) and now >= m.get("next_think", 0.0):
            self._think(world, p, replanning=True)

    def on_arrive(self, world, p, intent) -> bool:
        m = p.memory
        if intent == "hold":
            p.wait_for(self.cfg["hold_exit"]["check_sec"])
        elif intent == "chase":
            p.wait_for(0.3)                     # kavşakta pusu: bir sonraki tick yön düzelir
            m["next_chase"] = world.time
        elif intent == "alarm":
            p.wait_for(1.0)
        elif intent == "intercept":
            p.wait_for(2.0)
        elif intent == "heal":
            p.wait_for(2.0)
        elif intent == "patrol":
            m.pop("patrol_node", None)
            lo, hi = world.idle_range
            p.wait_for(world.rng.uniform(lo, hi))
        else:
            return False
        return True

    # =================================================================
    # Algı ve telsiz
    # =================================================================
    def _sense(self, world, p):
        now = world.time
        radio = world.radio
        sc = self.cfg["suspicion"]
        rules = world.rules
        g = world.graph
        for per in perceive(world, p, self.cfg["senses"]["sight"], self.cfg["senses"]["hearing"]):
            if per.kind != SEEN_THIEF:
                continue
            t = world.agent(per.other)
            it = radio.get(t.id)
            if it is None:
                it = Intel(t.id, t.x, t.y, now, t.node, t.next_node)
                radio[t.id] = it
                world.log("spotted", f"{p.name} telsiz: {t.name} görüldü", t)
            it.x, it.y, it.t, it.node, it.next_node = t.x, t.y, now, t.node, t.next_node
            # davranıştan çıkarım: soyarken / kasa açarken görmek
            if t.state == ACTING and t.activity is not None and t.activity.kind in ("rob", "vault"):
                act = t.activity
                job = (act.venue, act.kind, round(now - act.elapsed, 1))
                if job not in it.seen_jobs:
                    it.seen_jobs.add(job)
                    spec = rules.specs[act.venue]
                    if act.kind == "vault":
                        it.suspicion += spec.vault_cash * sc["seen_vault_factor"]
                    elif spec.requires_legendary:
                        it.suspicion += spec.loot * sc["legendary_factor"]
                    else:
                        it.suspicion += spec.loot * sc["seen_robbing_factor"]
            # aceleyle çıkışa koşan
            if t.state == MOVING and not it.rushing:
                d_exit = min(math.hypot(g.nodes[e].x - t.x, g.nodes[e].y - t.y)
                             for e in world.exit_nodes)
                if d_exit < sc["exit_rush_dist"]:
                    it.rushing = True
                    it.suspicion += sc["exit_rush_bonus"]
        mem = self.cfg["radio"]["intel_memory_sec"]
        for tid in [k for k, v in radio.items() if now - v.t > mem]:
            del radio[tid]

    # =================================================================
    # Seçenekler
    # =================================================================
    def _dist(self, world, p, node):
        if p.edge is not None:
            return (p.edge.geom_length - p.s) + world.dist.get(p.next_node, node)
        return world.dist.get(p.node, node)

    def _chase_node(self, world, p, it: Intel):
        cands = [n for n in (it.next_node, it.node) if n is not None]
        return min(cands, key=lambda n: (self._dist(world, p, n), n))

    def _others_with(self, world, p, kind, target):
        return [o for o in world.agents if o.team == POLICE and o is not p
                and o.visible and (o.memory.get("plan") or (None,))[:2] == (kind, target)]

    def _full_alarms(self, world, p) -> set[str]:
        """Ekibi dolan alarmlar: p bunlara ve soyan hırsıza gitmez. Ekip soygun başına
        toplamdır: yaralanıp dönen polis ekipte sayılır, yerine yenisi gelmez."""
        cap = self.cfg["alarm"]["max_responders"]
        if cap is None:
            return set()

        def on_it(o, venue, robber):
            kind, target = (o.memory.get("plan") or (None, None))[:2]
            return ((kind, target) in (("alarm", venue), ("chase", robber))
                    or (kind == "intercept" and target[0] == robber))

        full = set()
        for venue, robber in world.alarms.items():
            job = (venue, robber, world.agent(robber).inv.legendary_tries[venue])
            crew = []
            for o in world.agents:
                if o.team == POLICE:
                    if o.visible and on_it(o, venue, robber):
                        o.memory["alarm_job"] = job
                    if o.memory.get("alarm_job") == job:
                        crew.append(o)
            # fazlalık varsa küçük id'liler kalır; hepsi birden vazgeçmesin
            ahead = [o for o in crew if o.id < p.id] if p in crew else crew
            if len(ahead) >= cap:
                full.add(venue)
        return full

    def options(self, world, p) -> list[PoliceOption]:
        c, pers = self.cfg, p.personality
        share = world.combat.cfg["arrest"]["police_share"]
        g = world.graph
        out: list[PoliceOption] = []

        # yaralı: karakolda iyileş
        hc = c["heal"]
        if p.hp < hc["threshold_base"] + (1 - pers.risk_tolerance) * hc["threshold_extra"]:
            k = g.venue_by_name["Karakol"].node
            out.append(PoliceOption("heal", None, k, hc["score"], "karakolda iyileş"))

        full = self._full_alarms(world, p)
        covered = {world.alarms[v] for v in full}      # başkalarının ilgilendiği soyguncular

        # kovalama
        ch = c["chase"]
        need = ch["backup_need_at_risk0"] + (ch["backup_need_at_risk1"]
                                              - ch["backup_need_at_risk0"]) * pers.risk_tolerance
        for tid, it in world.radio.items():
            thief = world.agent(tid)
            if not thief.visible or tid in covered:
                continue
            node = self._chase_node(world, p, it)
            d = self._dist(world, p, node)
            if math.isinf(d):
                continue
            allies = self._others_with(world, p, "chase", tid)
            g_us = world.combat.power(p) + sum(world.combat.power(a) for a in allies)
            ratio = g_us / max(1e-6, world.combat.power(thief))
            win = min(1.0, ratio / need) ** 2
            crowd = 1.0 / (1.0 + own(p, "crowd_penalty", ch["crowd_penalty"]) * len(allies))
            value = (c["suspicion"]["base_thief_value"] + it.suspicion) * share
            T = d / p.speed + ch["overhead_sec"]
            score = value * win * crowd * (ch["pref_floor"] + pers.chase) / T
            out.append(PoliceOption("chase", tid, node, score, f"kovala {thief.name}"))

            # köprüde önünü kes (başkası kovalıyorsa)
            if allies:
                ic = c["intercept"]
                for b in g.bridges:
                    a_end, b_end = (int(x) for x in b.key.split("-"))
                    for near, far in ((a_end, b_end), (b_end, a_end)):
                        n = g.nodes[near]
                        if math.hypot(n.x - it.x, n.y - it.y) > ic["trigger_dist"]:
                            continue
                        if self._others_with(world, p, "intercept", (tid, far)):
                            continue
                        df = self._dist(world, p, far)
                        if math.isinf(df):
                            continue
                        Ti = df / p.speed + ch["overhead_sec"]
                        s = value * ic["factor"] * win * (ch["pref_floor"] + pers.chase) / Ti
                        out.append(PoliceOption("intercept", (tid, far), far, s,
                                                f"önünü kes ({b.name}): {thief.name}"))

        # alarm
        ac = c["alarm"]
        for venue in world.alarms:
            if venue in full:
                continue
            node = g.venue_by_name[venue].node
            d = self._dist(world, p, node)
            if math.isinf(d):
                continue
            n_resp = len(self._others_with(world, p, "alarm", venue))
            value = world.rules.specs[venue].loot * share
            score = value * (ac["pref_floor"] + pers.chase) / (d / p.speed + ac["overhead_sec"])
            out.append(PoliceOption("alarm", venue, node, score / (1 + 0.5 * n_resp),
                                    f"alarma koş: {venue}"))

        # çıkış tutma
        hx = c["hold_exit"]
        for e in world.exit_nodes:
            d = self._dist(world, p, e)
            if math.isinf(d):
                continue
            holders = self._others_with(world, p, "hold", e)
            if hx["camp_limit"] is not None and len(holders) >= hx["camp_limit"]:
                continue
            score = hx["rate"] * (hx["pref_floor"] + pers.hold_exit)
            if holders:
                score *= hx["crowd_factor"]
            score *= 30.0 / (30.0 + d / p.speed)
            side = "batı" if g.nodes[e].x < 600 else "doğu"
            out.append(PoliceOption("hold", e, e, score, f"{side} çıkışını tut"))

        # devriye
        pn = p.memory.get("patrol_node")
        if pn is None or pn == p.node:
            pn = world.rng.choice([n for n in world.target_nodes if n != p.node])
            p.memory["patrol_node"] = pn
        pr = own(p, "patrol_rate", c["patrol"]["rate"]) * (1.0 + 0.5 * (pers.chase - pers.hold_exit))
        venue = g.venue_by_node.get(pn)
        out.append(PoliceOption("patrol", pn, pn, pr, f"devriye: {venue.name if venue else pn}"))

        out.sort(key=lambda o: -o.score)
        return out

    # =================================================================
    # Karar
    # =================================================================
    def _think(self, world, p, replanning: bool):
        m = p.memory
        lo, hi = self.cfg["think_interval_sec"]
        m["next_think"] = world.time + world.rng.uniform(lo, hi)
        opts = self.options(world, p)
        m["options"] = [(o.label, o.score) for o in opts[:5]]
        if not opts:
            p.wait_for(1.0)
            return
        best = opts[0]
        if replanning:
            plan = m.get("plan")
            current = next((o for o in opts if o.key == plan), None)
            if current is not None and (current is best or
                                        best.score <= current.score
                                        * (1 + own(p, "commitment", self.cfg["switch_margin"]))):
                return
        self._execute(world, p, best)

    def _execute(self, world, p, o: PoliceOption):
        m = p.memory
        m["plan"] = o.key
        m["plan_label"] = o.label
        if o.kind == "chase":
            m["next_chase"] = world.time + self.cfg["chase_replan_sec"]
        intent = {"chase": "chase", "alarm": "alarm", "intercept": "intercept", "hold": "hold",
                  "patrol": "patrol", "heal": "heal"}[o.kind]
        path = world.path_to(p, o.node)
        if path is None:
            p.wait_for(1.0)
            return
        world.follow(p, path, intent)
        m["plan"] = o.key            # follow -> varış anında plan silinmiş olabilir; geri yaz
        m["plan_label"] = o.label

    def _steer_chase(self, world, p, tid) -> bool:
        """Kovalanan hırsızın son bilinen yönüne göre rotayı tazeler."""
        it = world.radio.get(tid)
        if it is None or not world.agent(tid).visible:
            return False
        node = self._chase_node(world, p, it)
        if p.state == MOVING and p.goal == node:
            return True
        path = world.path_to(p, node)
        if path is None:
            return False
        world.follow(p, path, "chase")
        return True
