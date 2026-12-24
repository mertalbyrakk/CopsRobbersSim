"""Simülasyon dünyası. Çizimden bağımsız; sabit adımlı tick(dt) ve seed'li RNG.

Dünya kuralları uygular (hareket, soygun, satış, çıkış). Karakterin ne yapacağına
kontrolcüsü karar verir (sim/controllers.py). Boşta kalan (IDLE) karakter için her
tick'te kontrolcünün on_idle'ı çağrılır.
"""
from __future__ import annotations

import random
from collections import Counter, deque
from dataclasses import dataclass

from . import robbery
from .agent import ACTING, DOWN, IDLE, JAILED, MOVING, OFF_DUTY, OUT, POLICE, THIEF, WAITING, Agent
from .combat import Combat
from .economy import Economy
from .config import load_config, resolve
from .graph import CityGraph
from .pathfinding import DistanceCache, astar, path_length
from .personality import police_roster, thief_roster
from .rules import Rules, VenueState


@dataclass
class Event:
    time: float
    kind: str
    text: str
    agent: int | None = None
    venue: str | None = None
    value: float = 0.0
    broadcast: bool = False     # bütün haritanın duyduğu olay (banka/galeri alarmı)


class World:
    def __init__(self, cfg: dict | None = None, seed: int | None = None,
                 graph: CityGraph | None = None, rules_cfg: dict | None = None,
                 venues_cfg: dict | None = None, controllers: dict | None = None,
                 personalities_cfg: dict | None = None, combat_cfg: dict | None = None,
                 economy_cfg: dict | None = None, events_cfg: dict | None = None):
        self.cfg = cfg or load_config("sim")
        self.seed = self.cfg["seed"] if seed is None else seed
        self.rng = random.Random(self.seed)
        self.graph = graph or CityGraph.load(resolve(self.cfg["graph_path"]),
                                             self.cfg["bridges"]["names"])
        self.rules = Rules(rules_cfg or load_config("rules"), venues_cfg or load_config("venues"),
                           self.graph)
        self.venue_states = {name: VenueState(name) for name in self.rules.specs}
        self.alarms: dict[str, int] = {}          # aktif banka/galeri soygunları -> hırsız id
        self.events: deque[Event] = deque(maxlen=self.rules.cfg["event_log_size"])
        self.notes: dict[int, deque] = {}        # ajan id -> son kısa olaylar (karakter paneli)
        self.event_counts: Counter = Counter()

        self.time = 0.0
        self.tick_count = 0
        wander = self.cfg["test_wander"]
        self.allow_through_venues = wander["allow_through_venues"]
        self.idle_range = tuple(wander["idle_at_venue_sec"])
        self.target_nodes = [v.node for v in self.graph.venues if v.tur != "karakol"]
        self.exit_nodes = [n.id for n in self.graph.nodes.values() if n.kind == "cikis"]
        rk = set(self.rules.cfg["exit"]["respawn_node_kinds"])
        self.respawn_nodes = [n.id for n in self.graph.nodes.values() if n.kind in rk]

        self.dist = DistanceCache(self.graph, self.allow_through_venues)
        self.personalities_cfg = personalities_cfg or load_config("personalities")

        self.combat = Combat(combat_cfg or load_config("combat"))
        self.economy = Economy(economy_cfg or load_config("economy"))
        self.records: dict = {}            # "level 3'e ilk ulaşan" gibi rekorlar
        self.radio: dict = {}              # polis telsizi: hırsız id -> Intel
        self.hostile_pairs: set = set()    # 5. aşama: birbirine saldıran hırsız çiftleri

        from .ai_police import PoliceAI
        from .ai_thief import ThiefAI
        from .controllers import TestThiefController, WanderController
        if controllers is None:
            ac = self.cfg["agents"]
            thief_ctrl = ThiefAI() if ac.get("thief_controller", "ai") == "ai" else TestThiefController()
            police_ctrl = PoliceAI() if ac.get("police_controller", "ai") == "ai" else WanderController()
            controllers = {THIEF: thief_ctrl, POLICE: police_ctrl}
        self.controllers = controllers
        self.agents: list[Agent] = []
        self._spawn_agents()
        from .events import Events
        self.events_mgr = Events(self, events_cfg or load_config("events"))

    # --- kurulum --------------------------------------------------------
    def _spawn_agents(self) -> None:
        ac, mv = self.cfg["agents"], self.cfg["movement"]
        police_start = self.graph.venue_by_name.get(ac.get("police_start_at") or "")
        roster = thief_roster(self.personalities_cfg)
        counters: Counter = Counter()

        gear_rng = random.Random(self.seed * 7919 + 1)   # ayrı RNG: kadroyu/başlangıcı değiştirmez
        te = self.cfg.get("test_equipment", {})

        def add(team, name, mult, start, personality=None):
            a = Agent(len(self.agents), team, name, 0.0, start)
            a.personality = personality
            if te.get("random"):
                a.level = gear_rng.randint(*te["level"])
                if team == THIEF:
                    a.weapon_level = gear_rng.randint(*te["thief_weapon"])
                    a.armor_level = gear_rng.randint(*te["thief_armor"])
                    a.car_level = gear_rng.randint(*te["thief_car"])
            if team == POLICE:
                # polis level atlayınca silahı, zırhı ve arabası o levele yükselir
                a.weapon_level = a.armor_level = a.car_level = a.level
            self.apply_car(a)
            a.update_position(self.graph)
            a.wait_for(self.rng.uniform(0.0, 1.0))
            self.agents.append(a)

        for pers in roster:
            counters[pers.type_name] += 1
            add(THIEF, f"{pers.type_name}-{counters[pers.type_name]}", None,
                self.rng.choice(self.target_nodes), pers)
        pcount: Counter = Counter()
        for pers in police_roster(self.personalities_cfg):
            pcount[pers.type_name] += 1
            start = police_start.node if police_start else self.rng.choice(self.target_nodes)
            add(POLICE, f"{pers.type_name}-{pcount[pers.type_name]}", None,
                start, pers)

    def apply_car(self, a: Agent) -> None:
        """Hız sadece araba seviyesine ve tarafa bağlıdır (araba değişince tekrar çağrılır)."""
        mv = self.cfg["movement"]
        a.speed = mv["base_speed"] * float(mv["car_speed"][a.team][str(a.car_level)])

    def agent(self, agent_id: int) -> Agent:
        return self.agents[agent_id]

    # --- olaylar --------------------------------------------------------
    def log(self, kind: str, text: str, agent: Agent | None = None, venue: str | None = None,
            value: float = 0.0, broadcast: bool = False) -> None:
        self.events.append(Event(self.time, kind, text, agent.id if agent else None, venue,
                                 value, broadcast))
        self.event_counts[kind] += 1

    def note(self, agent: Agent, text: str) -> None:
        """Karakterin kendi kısa olay geçmişine yazar (ör. 'Level 2 oldu', 'Silah 2 aldı')."""
        self.notes.setdefault(agent.id, deque(maxlen=20)).append((self.time, text))

    def agent_notes(self, agent: Agent, n: int = 5) -> list[tuple[float, str]]:
        return list(self.notes.get(agent.id, ()))[-n:]

    # --- rota -----------------------------------------------------------
    def plan_from(self, agent: Agent) -> int:
        """Rota planlanacak düğüm: kenar üzerindeyse kenarın ucu."""
        return agent.next_node if agent.edge is not None else agent.node

    def path_to(self, agent: Agent, node: int) -> list[int] | None:
        return astar(self.graph, self.plan_from(agent), node, self.allow_through_venues)

    def nearest(self, agent: Agent, nodes) -> tuple[int, list[int]] | None:
        """Aday düğümlerden yol uzunluğuna göre en yakını ve yolu."""
        best = None
        for n in nodes:
            p = self.path_to(agent, n)
            if p is None:
                continue
            d = path_length(self.graph, p) if len(p) > 1 else 0.0
            if best is None or d < best[0]:
                best = (d, n, p)
        return (best[1], best[2]) if best else None

    def follow(self, agent: Agent, path: list[int], intent: str | None) -> None:
        """Hazır yolu takip ettirir; varışta intent uygulanır."""
        if agent.edge is None and len(path) == 1:
            agent.intent = intent
            agent.goal = path[0]
            self._on_arrive(agent)
            return
        agent.set_path(self.graph, path)
        agent.intent = intent

    def go_to(self, agent: Agent, node: int, intent: str | None) -> bool:
        path = self.path_to(agent, node)
        if path is None:
            return False
        self.follow(agent, path, intent)
        return True

    def replan_all(self) -> int:
        """Köprü durumu değişince çağrılır. Rotası kapalı kenar içerenleri yeniden planlar."""
        changed = 0
        for a in self.agents:
            if a.state != MOVING or a.goal is None:
                continue
            origin = self.plan_from(a)
            nodes = [origin] + a.route
            uses_closed = any(
                self.graph.edge_between(nodes[i], nodes[i + 1]).id in self.graph.closed_edges
                for i in range(len(nodes) - 1)
            )
            if not uses_closed:
                continue
            path = astar(self.graph, origin, a.goal, self.allow_through_venues)
            if path:
                a.set_path(self.graph, path)
            else:
                # Hedefe yol kalmadı: kenarın ucunda dur, kontrolcü yeniden karar versin
                a.route = []
                a.goal = origin
                a.intent = None
            changed += 1
        return changed

    # --- köprü kontrolü -------------------------------------------------
    def toggle_bridge(self, index: int) -> bool:
        closed = self.graph.toggle_bridge(index)
        self.log("bridge", f"{self.graph.bridges[index].name} {'kapatıldı' if closed else 'açıldı'}",
                 broadcast=True)
        self.replan_all()
        return closed

    def toggle_all_bridges(self) -> bool:
        closed = self.graph.toggle_all_bridges()
        self.log("bridge", f"Bütün köprüler {'kapatıldı' if closed else 'açıldı'}", broadcast=True)
        self.replan_all()
        return closed

    # --- varış ----------------------------------------------------------
    def _on_arrive(self, a: Agent) -> None:
        intent = a.intent
        a.intent = None
        a.goal = None
        a.state = IDLE
        a.arrivals += 1
        ok = True
        if intent == "rob":
            ok = robbery.start_robbery(self, a)
        elif intent == "vault":
            ok = robbery.start_vault(self, a)
        elif intent == "sell":
            ok = robbery.start_sell(self, a)
        elif intent == "exit":
            ok = robbery.exit_map(self, a)
        elif intent == "wander":
            a.wait_for(self.rng.uniform(*self.idle_range))
        elif intent is not None:
            # dünyanın bilmediği niyet (ör. polisin 'hold'): kontrolcü işler; işlemezse
            # karakter IDLE kalır ve bir sonraki tick'te yeniden karar verir
            self.controllers[a.team].on_arrive(self, a, intent)
        if not ok:
            a.state = IDLE     # yapılamadı: kontrolcü bir sonraki tick'te yeniden karar verir

    def _respawn(self, a: Agent) -> None:
        a.node = self.rng.choice(self.respawn_nodes)
        a.edge, a.route, a.s = None, [], 0.0
        a.civilian = True
        a.state = IDLE
        a.update_position(self.graph)
        self.combat.reset_after_fight(a)
        why = " (öldükten sonra)" if a.memory.pop("dead", False) else ""
        self.log("respawn", f"{a.name} haritaya sivil olarak döndü{why}", a)

    # --- adım -----------------------------------------------------------
    def tick(self, dt: float | None = None) -> None:
        dt = self.cfg["tick_dt"] if dt is None else dt
        for a in self.agents:
            if a.state == MOVING:
                if a.step(self.graph, dt) or (a.edge is None and not a.route):
                    self._on_arrive(a)
            elif a.state == ACTING:
                a.activity.elapsed += dt
                if a.activity.elapsed >= a.activity.duration:
                    robbery.finish_activity(self, a)
            elif a.state == WAITING:
                a.wait -= dt
                if a.wait <= 0:
                    a.state = IDLE
            elif a.state == OUT:
                a.wait -= dt
                if a.wait <= 0:
                    self._respawn(a)
            elif a.state in (JAILED, DOWN, OFF_DUTY):
                a.wait -= dt
                if a.wait <= 0:
                    was_off = a.state == OFF_DUTY
                    a.state = IDLE          # karakolda; hırsız sivil olarak devam eder
                    a.memory.pop("plan", None)
                    if was_off:
                        self.log("release", f"{a.name} vardiyadan döndü", a)
                    else:
                        self.log("release", f"{a.name} karakoldan çıktı"
                                 + (" (sivil)" if a.team == THIEF else ""), a)
            ctrl = self.controllers[a.team]
            if a.state == IDLE:
                ctrl.on_idle(self, a)
            else:
                ctrl.on_tick(self, a)
        self.combat.step(self, dt)
        self.events_mgr.tick(dt)
        self.time += dt
        self.tick_count += 1

    def run(self, seconds: float) -> None:
        """Çizimsiz koşu: verilen simülasyon süresi kadar tick atar."""
        dt = self.cfg["tick_dt"]
        for _ in range(int(round(seconds / dt))):
            self.tick(dt)

    # --- raporlama ------------------------------------------------------
    def thieves(self) -> list[Agent]:
        return [a for a in self.agents if a.team == THIEF]

    def leaderboard(self) -> list[Agent]:
        return sorted(self.thieves(), key=lambda a: (-a.inv.total_banked, a.id))
