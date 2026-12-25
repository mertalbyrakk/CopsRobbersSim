"""Hırsız yapay zekası: fayda tabanlı (utility AI). pygame yok.

Hırsız birkaç saniyede bir bütün seçeneklerine puan verir, en yüksek puanlıyı yapar.

Değer modeli
------------
- Taşınan para güvendeki para kadar değerli değildir ve çoğaldıkça değeri azalır:
      worth(C) = C / (1 + k * max(fear_floor, (1 - risk)^risk_exp) * C / C_ref)
  Risk toleransı düşük hırsız için dolu cep daha "ağırdır", erken satar/çıkar.
- Her seçeneğin süresi T (yol + bekleme + iş) ve bu sürede taşınanı kaybetme ihtimali
      p = 1 - exp(-h * T)
  vardır. h = taban tehlike + algılanan tehdit * min(1, ufuk / T) (görülen polis/hırsız,
  duyulan ses, banka/galeri alarmı). Tehdit kalıcı değildir; ufuk bunu temsil eder.
  Algı kişiliğe göre büyütülür/küçültülür. Beklemenin de bedeli vardır: -h * worth(C).
- Beklenen değer artışı:
      soygun:  (1-p) * worth(C + G) - worth(C)
      güvene alma (sat + çık): (1-p) * güvene_giren - worth(C)
- Puan = beklenen artış / T^e,  e = 1 - sabır * patience_relief  (sabırlı uzun işi sever)
- Açgözlülük büyük hedefi büyütür: G_eff = G * (G / G_ref)^(size_exp * (greed - 0.5)),
  kombo bonusunu da daha çok önemser.
- Saldırganlık başka hırsızlardan ve alarmdan korkuyu azaltır (saldırı ve pusu
  seçenekleri 5. aşamada çatışmayla gelecek).

Bilgi
-----
Hırsız mekanların bekleme sürelerini uzaktan bilemez: kendi 90 sn kuralını bilir,
görme mesafesindeki mekanları görür, gerisini gidince öğrenir ve hatırlar.
Banka/galeri alarmı herkese duyurulduğu için bilinir.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import robbery
from .agent import ACTING, MOVING, OFF_MAP_STATES, POLICE, THIEF, WAITING
from .config import load_config
from .controllers import Controller
from .inventory import LEGENDARY, RARE
from .personality import own
from .senses import HEARD, SEEN_POLICE, SEEN_THIEF, perceive


@dataclass
class Option:
    kind: str            # rob | legendary | vault | bank | exit | flee
    venue: str | None
    node: int            # gidilecek düğüm
    score: float
    gain: float          # beklenen değer artışı (puanlamadan önce)
    time: float          # toplam süre T
    p_loss: float
    wait: float = 0.0    # hedefte bekleme süresinin dolmasını bekleme
    target: int | None = None   # saldırı hedefi (hırsız id)
    text: str | None = None     # özel etiket

    @property
    def key(self) -> tuple:
        if self.kind == "attack":
            return ("attack", self.target)
        return (self.kind, self.venue, self.node)

    def label(self) -> str:
        if self.text:
            return self.text
        names = {"rob": "soy", "legendary": "BÜYÜK SOYGUN", "vault": "kasayı aç",
                 "bank": "sat ve çık", "exit": "çık", "flee": "kaç"}
        v = f" {self.venue}" if self.venue else ""
        w = f" (bekle {self.wait:.0f} sn)" if self.wait > 0.5 else ""
        return f"{names.get(self.kind, self.kind)}{v}{w}"


INTENT = {"rob": "rob", "legendary": "rob", "vault": "vault", "bank": "sell", "exit": "exit",
          "flee": "flee", "attack": "attack", "ambush": "ambush", "pickup": "pickup"}


class ThiefAI(Controller):
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or load_config("ai_thief")
        c = self.cfg
        self.sight = c["senses"]["sight"]
        self.hearing = c["senses"]["hearing"]
        self.memory_sec = c["senses"]["memory_sec"]
        self.sound_memory_sec = c["senses"]["sound_memory_sec"]
        self._world_consts = None
        self._spots = None          # (world, [(düğüm, tür)]) pusu yerleri

    # =================================================================
    # Arayüz
    # =================================================================
    def on_idle(self, world, a):
        self._sense(world, a)
        self._think(world, a, replanning=False)

    def on_tick(self, world, a):
        if a.state in OFF_MAP_STATES:
            return
        m, now = a.memory, world.time
        if a.inv.carried_value > 0:
            m["carry_time"] = m.get("carry_time", 0.0) + (world.cfg["tick_dt"])
        if now >= m.get("next_alert", 0.0):
            m["next_alert"] = now + self.cfg["alert_interval_sec"]
            self._sense(world, a)
            if self._should_flee(world, a):
                self._flee(world, a)
                return
            if a.concealed and a.state == WAITING:
                self._ambush_check(world, a)
        plan = m.get("plan")
        if plan and plan[0] == "attack" and now >= m.get("next_steer", 0.0):
            m["next_steer"] = now + self.cfg["attack"]["steer_sec"]
            if not self._steer_attack(world, a, plan[1]):
                self._end_attack(world, a)
                a.wait_for(0.1)
                return
        if (a.state == MOVING and plan and plan[0] == "legendary"
                and not self._coast_clear(world, a, plan[1])):
            m["next_think"] = 0.0               # yolda polis gördü: varmadan yeniden düşün
        if a.state == MOVING and now >= m.get("next_think", 0.0):
            self._think(world, a, replanning=True)

    def on_arrive(self, world, a, intent) -> bool:
        if intent == "ambush":
            a.wait_for(self.cfg["ambush"]["wait_sec"])
            a.concealed = True                     # hareketsiz ve gizli: pusuda
            return True
        if intent == "pickup":
            a.wait_for(0.1)                        # anahtar varışta otomatik alınır; sonra düşün
            return True
        if intent == "attack":
            a.wait_for(0.3)                        # hedef yakında; bir sonraki yönlendirmede devam
            a.memory["next_steer"] = world.time
            return True
        return False

    # =================================================================
    # Algı ve hafıza
    # =================================================================
    def _sense(self, world, a):
        m, now = a.memory, world.time
        seen = m.setdefault("seen", {})
        prev_d = m.setdefault("prev_dist", {})
        for p in perceive(world, a, self.sight, self.hearing):
            old = seen.get(p.other)
            if old is not None and now - old[3] <= self.cfg["alert_interval_sec"] * 1.5:
                prev_d[p.other] = math.hypot(old[1] - a.x, old[2] - a.y)
            else:
                prev_d.pop(p.other, None)
            seen[p.other] = (p.kind, p.x, p.y, now)
            if p.kind == SEEN_THIEF:
                self._infer(world, a, world.agent(p.other))
        intel = m.setdefault("intel", {})
        for oid in [k for k, v in intel.items() if now - v["t"] > self.cfg["inference"]["memory_sec"]]:
            del intel[oid]
        for oid in [k for k, v in seen.items()
                    if now - v[3] > (self.sound_memory_sec if v[0] == HEARD else self.memory_sec)]:
            del seen[oid]
            prev_d.pop(oid, None)
        # Görme mesafesindeki mekanların durumunu gerçekten görür
        blocked = m.setdefault("blocked", {})
        g = world.graph
        for name, st in world.venue_states.items():
            n = g.nodes[g.venue_by_name[name].node]
            if math.hypot(n.x - a.x, n.y - a.y) > self.sight:
                continue
            left = 0.0
            if st.robber is not None and st.robber != a.id:
                r = world.agent(st.robber)
                if r.activity is not None:
                    left = (r.activity.duration - r.activity.elapsed) + world.rules.cd_other
            others = world.rules.cd_other - (now - st.last_robbed_at)
            if st.last_by.get(a.id) != st.last_robbed_at:
                left = max(left, others)
            if left > 0:
                blocked[name] = now + left
            else:
                blocked.pop(name, None)

    def _infer(self, world, a, o) -> None:
        """Görülen hırsızın ne taşıdığını davranışından tahmin eder (ganimet görünmez)."""
        ic = self.cfg["inference"]
        now = world.time
        it = a.memory.setdefault("intel", {}).setdefault(
            o.id, {"susp": 0.0, "jobs": set(), "rush": False, "t": now})
        it["t"] = now
        if o.state == ACTING and o.activity is not None and o.activity.kind in ("rob", "vault"):
            act = o.activity
            job = (act.venue, act.kind, round(now - act.elapsed, 1))
            if job not in it["jobs"]:
                it["jobs"].add(job)
                spec = world.rules.specs[act.venue]
                it["susp"] += spec.vault_cash if act.kind == "vault" else spec.loot
        if o.state == MOVING and not it["rush"]:
            g = world.graph
            d = min(math.hypot(g.nodes[e].x - o.x, g.nodes[e].y - o.y) for e in world.exit_nodes)
            if d < ic["exit_rush_dist"]:
                it["rush"] = True
                it["susp"] += ic["exit_rush_bonus"]

    def _block_left(self, world, a, venue: str) -> float:
        """Hırsızın BİLDİĞİ kadarıyla mekanın kendisi için açılmasına kalan süre."""
        st = world.venue_states[venue]
        now = world.time
        own = 0.0
        mine = st.last_by.get(a.id)
        if mine is not None:
            own = world.rules.cd_same - (now - mine)
        other = a.memory.get("blocked", {}).get(venue, 0.0) - now
        return max(0.0, own, other)

    # =================================================================
    # Değer, tehdit, süre
    # =================================================================
    def _consts(self, world):
        if self._world_consts is None or self._world_consts[0] is not world:
            r = world.rules
            vault_mean = sum(r.specs[n].vault_cash for n in r.vault_venues) / max(1, len(r.vault_venues))
            leg_mean = sum(r.specs[n].loot for n in r.legendary_venues) / max(1, len(r.legendary_venues))
            v = self.cfg["value"]
            self._world_consts = (world, vault_mean * v["rare_key_value_factor"],
                                  leg_mean * v["legendary_key_value_factor"])
        return self._world_consts[1], self._world_consts[2]

    def _worth(self, a, c: float) -> float:
        v = self.cfg["value"]
        r = a.personality.risk_tolerance
        fear = max(own(a, "fear_floor", v["fear_floor"]), (1.0 - r) ** v["risk_exp"])
        fear *= a.memory.get("exposure", 1.0)          # güçlüyse cebindeki daha güvende
        return c / (1.0 + v["carried_discount"] * fear * c / v["carried_ref"])

    def _greedy(self, a, g: float) -> float:
        if g <= 0:
            return 0.0
        v = self.cfg["value"]
        return g * (g / v["greed_ref"]) ** (v["greed_size_exp"] * (a.personality.greed - 0.5))

    def base_hazard(self, a) -> float:
        """Tecrübeden öğrenilen kayıp riski (saniyede): (önsel + kayıplar) / (önsel süre + taşıma süresi).

        Kayıp = taşırken tutuklanmak ya da öldürülmek. Önsel, config'teki base_hazard'dır."""
        r = self.cfg["risk"]
        prior_t = r["learn_prior_sec"]
        losses = a.inv.arrested + a.inv.deaths
        t = a.memory.get("carry_time", 0.0)
        return (r["base_hazard"] * prior_t + losses) / (prior_t + t) * a.memory.get("exposure", 1.0)

    def _update_exposure(self, world, a) -> None:
        """Savunmasızlık (0-1): polislerden güçlü hırsız daha az kaybeder, o kadar da az korkar.

        max(1, kendi gücü * can / polislerin ortalama gücü)^-power_trust. Zayıfken 1'dir."""
        trust = own(a, "power_trust", self.cfg["value"]["power_trust"])
        ratio = self._power_ratio(world, a) if trust else None
        a.memory["exposure"] = max(1.0, ratio) ** -trust if ratio else 1.0

    @staticmethod
    def _power_ratio(world, a) -> float | None:
        """Kendi gücü (canla orantılı) / polislerin ortalama gücü. Polis leveli duyurulur."""
        cb = world.combat
        police = [cb.base_power(o) for o in world.agents if o.team == POLICE]
        if not police:
            return None
        return cb.base_power(a) * a.hp / cb.max_hp / (sum(police) / len(police))

    def _hazard_at(self, world, a, x: float, y: float) -> float:
        r = self.cfg["risk"]
        pers = a.personality
        now = world.time
        total = 0.0
        for kind, sx, sy, t in a.memory.get("seen", {}).values():
            if kind == SEEN_POLICE:
                w = r["police_weight"]
            elif kind == SEEN_THIEF:
                w = r["thief_weight"] * (1.0 - pers.aggression)
            elif kind == HEARD:
                w = r["unknown_weight"] * (1.0 - 0.5 * pers.aggression)
            else:
                continue
            span = self.sound_memory_sec if kind == HEARD else self.memory_sec
            decay = max(0.0, 1.0 - (now - t) / span)
            f = max(0.0, 1.0 - math.hypot(sx - x, sy - y) / r["threat_radius"])
            total += w * f * decay
        g = world.graph
        for venue, robber in world.alarms.items():
            if robber == a.id:
                continue
            n = g.nodes[g.venue_by_name[venue].node]
            f = max(0.0, 1.0 - math.hypot(n.x - x, n.y - y) / r["alarm_radius"])
            total += r["alarm_weight"] * (1.0 - 0.5 * pers.aggression) * f
        mult = r["perception_mult_at_risk0"] + (r["perception_mult_at_risk1"]
                                                 - r["perception_mult_at_risk0"]) * pers.risk_tolerance
        return total * mult * a.memory.get("exposure", 1.0)

    def _strong_enough(self, world, a) -> bool:
        """Banka/galeri için polise göre yeterince güçlü mü?"""
        need = self.cfg["legendary"]["min_strength"]
        if need is None:
            return True
        ratio = self._power_ratio(world, a)
        return ratio is None or ratio >= need

    def _coast_clear(self, world, a, venue: str) -> bool:
        """Hatırladığı polislerin hepsi hem kendisinden hem hedeften yeterince uzakta mı?"""
        lim = self.cfg["legendary"]["clear_dist"]
        if lim is None:
            return True
        n = world.graph.nodes[world.graph.venue_by_name[venue].node]
        return all(math.hypot(x - a.x, y - a.y) > lim and math.hypot(x - n.x, y - n.y) > lim
                   for kind, x, y, _ in a.memory.get("seen", {}).values() if kind == SEEN_POLICE)

    def _dist(self, world, a, node: int) -> float:
        if a.edge is not None:
            return (a.edge.geom_length - a.s) + world.dist.get(a.next_node, node)
        return world.dist.get(a.node, node)

    def _time_exp(self, a) -> float:
        return 1.0 - a.personality.patience * self.cfg["time"]["patience_relief"]

    def _finish(self, world, a, kind, venue, node, T, threat, value_after, worth_now, wait=0.0,
                risky_T=None, extra_h=0.0):
        """threat: algılanan anlık tehdit (zamanla söner, threat_horizon_sec ile sınırlı).
        risky_T: kayıp riskinin geçerli olduğu süre (harita dışı süre risksizdir)."""
        rt = T if risky_T is None else risky_T
        r = self.cfg["risk"]
        h = self.base_hazard(a) + extra_h + threat * min(1.0, r["threat_horizon_sec"] / max(rt, 1e-6))
        p = 1.0 - math.exp(-h * rt)
        gain = (1.0 - p) * value_after - worth_now
        score = gain / max(1.0, T) ** self._time_exp(a)
        return Option(kind, venue, node, score, gain, T, p, wait)

    # =================================================================
    # Seçenekler
    # =================================================================
    def options(self, world, a) -> list[Option]:
        inv, rules, g = a.inv, world.rules, world.graph
        self._update_exposure(world, a)
        base = self.base_hazard(a)
        h_self = self._hazard_at(world, a, a.x, a.y)
        carried = inv.carried_value
        worth_now = self._worth(a, carried)
        rare_val, leg_val = self._consts(world)
        cw = self.cfg["value"]["combo_greed_weight"] * (0.5 + a.personality.greed)
        out: list[Option] = []

        def venue_opt(kind, name, action_sec, value, extra_h=0.0):
            node = g.venue_by_name[name].node
            d = self._dist(world, a, node)
            if math.isinf(d):
                return
            travel = d / a.speed
            wait = 0.0
            if kind in ("rob", "legendary"):
                wait = max(0.0, self._block_left(world, a, name) - travel)
            T = travel + wait + action_sec
            n = g.nodes[node]
            threat = 0.5 * (h_self + self._hazard_at(world, a, n.x, n.y))
            out.append(self._finish(world, a, kind, name, node, T, threat,
                                    self._worth(a, carried + value), worth_now, wait,
                                    extra_h=extra_h))

        # küçük mekan soygunları
        for name in rules.small_venues:
            spec = rules.specs[name]
            st = world.venue_states[name]
            loot = spec.loot * rules.heat_factor(st, world.time)
            combo_gain = ((inv.goods + loot) * rules.combo_bonus(inv.combo + 1)
                          - inv.goods * rules.combo_bonus(inv.combo))
            value = self._greedy(a, loot) + spec.rare_key_p * rare_val + combo_gain * cw
            venue_opt("rob", name, spec.rob_sec, value)

        # banka / galeri (legendary key varsa)
        if inv.has_key(LEGENDARY) and self._strong_enough(world, a):
            for name in rules.legendary_venues:
                if name in world.alarms or not self._coast_clear(world, a, name):
                    continue
                spec = rules.specs[name]
                venue_opt("legendary", name, spec.rob_sec, self._greedy(a, spec.loot),
                          self.cfg["risk"]["legendary_hazard"])

        # kasalar (rare key)
        for name in sorted({k.venue for k in inv.keys if k.kind == RARE}):
            spec = rules.specs[name]
            venue_opt("vault", name, spec.vault_sec,
                      self._greedy(a, spec.vault_cash) + spec.vault_legendary_p * leg_val)

        # güvene alma: haritadan çıkıp geri dönmek de zaman alır (harita dışı + dönüş yolu)
        ex = rules.cfg["exit"]["out_of_map_sec"]
        reentry = (ex[0] + ex[1]) / 2 + self.cfg["value"]["reentry_extra_sec"]
        exits = world.exit_nodes
        if inv.goods > 0:
            best = None
            sell_sec = rules.cfg["sell_sec"]
            for v in g.venues:
                if v.tur != "satis":
                    continue
                d1 = self._dist(world, a, v.node)
                d2 = min(world.dist.get(v.node, e) for e in exits)
                risky = (d1 + d2) / a.speed + sell_sec
                if best is None or risky < best[0]:
                    best = (risky, v)
            if best and not math.isinf(best[0]):
                risky, v = best
                sn = g.nodes[v.node]
                threat = (h_self + self._hazard_at(world, a, sn.x, sn.y)) / 2
                secured = inv.cash + inv.goods * (1.0 + rules.combo_bonus(inv.combo))
                out.append(self._finish(world, a, "bank", v.name, v.node, risky + reentry, threat,
                                        secured, worth_now, risky_T=risky))
        if inv.cash > 0:
            best = min(((self._dist(world, a, e), e) for e in exits), default=None)
            if best and not math.isinf(best[0]):
                d, e = best
                en = g.nodes[e]
                threat = (h_self + self._hazard_at(world, a, en.x, en.y)) / 2
                value_after = inv.cash + self._worth(a, inv.goods)
                out.append(self._finish(world, a, "exit", None, e, d / a.speed + reentry, threat,
                                        value_after, worth_now, risky_T=d / a.speed))
        # yere düşmüş legendary key (event): herkes duydu, ilk ulaşan alır
        for gk in world.events_mgr.ground_keys:
            d = self._dist(world, a, gk.node)
            if math.isinf(d):
                continue
            threat = 0.5 * (h_self + self._hazard_at(world, a, gk.x, gk.y))
            value = self._greedy(a, leg_val) * (0.5 + a.personality.greed)
            o = self._finish(world, a, "pickup", None, gk.node, d / a.speed, threat,
                             self._worth(a, carried + value), worth_now)
            o.text = f"yerdeki legendary key'i kap ({gk.node})"
            out.append(o)
        out.extend(self._attack_options(world, a, h_self, worth_now))
        out.extend(self._ambush_options(world, a, h_self, worth_now))
        # Beklemek de bedava değil: olduğu yerde dururken de taşıdığını kaybedebilir.
        self._wait_score = -(base + h_self) * worth_now
        out.sort(key=lambda o: -o.score)
        return out

    # =================================================================
    # Karar
    # =================================================================
    def _think(self, world, a, replanning: bool):
        m = a.memory
        lo, hi = self.cfg["think_interval_sec"]
        m["next_think"] = world.time + world.rng.uniform(lo, hi)
        m["thinks"] = m.get("thinks", 0) + 1
        opts = self.options(world, a)
        m["options"] = [(o.label(), o.score) for o in opts[:5]]
        if not opts or opts[0].score <= min(0.0, self._wait_score):
            if not replanning:
                a.wait_for(1.0)
                m["plan"] = None
                m["plan_label"] = "bekliyor (her seçenek riskli)"
            return
        best = opts[0]
        margin = 1 + own(a, "commitment", self.cfg["switch_margin"])
        if not replanning and (m.get("plan") or (None,))[0] == "attack":
            # saldırırken kavşakta bir an durdu: hedefini her durakta baştan seçmesin
            current = next((o for o in opts if o.key == m["plan"]), None)
            if current is not None and best.score <= current.score * margin:
                best = current
        if replanning:
            plan = m.get("plan")
            if plan is not None and plan[0] == "flee" and world.time < m.get("flee_until", -1.0):
                return                      # kaçış süresi dolana kadar kaçmaya devam
            current = next((o for o in opts if plan is not None and o.key == plan), None)
            if current is not None and (current is best or
                                        best.score <= current.score * margin):
                return
            m["switches"] = m.get("switches", 0) + 1
        self._execute(world, a, best)

    def _execute(self, world, a, o: Option):
        m = a.memory
        if (m.get("plan") or (None,))[0] == "attack" and o.kind != "attack":
            self._end_attack(world, a)
        if o.kind == "attack":
            self._start_attack(world, a, o)
            return
        here = a.edge is None and a.node == o.node
        if here and o.wait > 0:
            a.wait_for(o.wait + 0.05)
            m["plan"] = o.key
            m["plan_label"] = o.label()
            return
        path = world.path_to(a, o.node)
        if path is None:
            a.wait_for(1.0)
            return
        m["plan"] = o.key
        m["plan_label"] = o.label()
        world.follow(a, path, INTENT[o.kind])

    # =================================================================
    # Kaçış
    # =================================================================
    def _police_danger(self, world, a) -> float:
        """Şu an görülen ve yaklaşan (ya da çok yakın) polisten gelen tehlike 0-1."""
        ab = self.cfg["abort"]
        dist_lim = ab["police_dist"]
        prev = a.memory.get("prev_dist", {})
        danger = 0.0
        for oid, (kind, x, y, t) in a.memory.get("seen", {}).items():
            if kind != SEEN_POLICE or world.time - t > self.cfg["alert_interval_sec"] * 1.5:
                continue  # sadece şu an gördüğü polis
            d = math.hypot(x - a.x, y - a.y)
            approaching = oid in prev and d < prev[oid] - 1.0
            if not approaching and d > ab["close_dist"]:
                continue  # uzaklaşan / duran polis, yakında da değil
            danger = max(danger, 1.0 - d / dist_lim)
        return danger

    def _fight_or_flight(self, world, a):
        """Yakındaki polislere karşı: 'fight' (yerinde dur, çatış), 'flight' ya da None."""
        f = self.cfg["fight"]
        cb = world.combat
        enemies = [o for o in world.agents
                   if o.visible and o is not a
                   and (o.team == POLICE and not a.civilian
                        or frozenset((a.id, o.id)) in world.hostile_pairs)
                   and math.hypot(o.x - a.x, o.y - a.y) <= cb.range(o) * f["engage_mult"]]
        if not enemies:
            a.memory.pop("stance", None)
            return None
        pers = a.personality
        need = f["base"] - f["aggression_w"] * pers.aggression - f["risk_w"] * pers.risk_tolerance
        win = cb.predict_win(a, [], enemies)
        stance = "fight" if win >= need else "flight"
        if a.memory.get("stance") != stance:
            a.memory["stance"] = stance
            if stance == "fight":
                world.log("stand", f"{a.name} kaçmıyor, çatışmaya giriyor", a)
        return stance

    def _hostile_to_me(self, world, a):
        return [world.agent(next(iter(p - {a.id}))) for p in world.hostile_pairs if a.id in p]

    def _should_flee(self, world, a) -> bool:
        if a.civilian and not self._hostile_to_me(world, a):
            return False                      # polis sivili tanımaz, kimse saldırmıyor
        if a.state not in (ACTING, MOVING, WAITING):
            return False
        now = world.time
        m = a.memory
        fleeing = (a.state == MOVING and (m.get("plan") or (None,))[0] == "flee"
                   and now < m.get("flee_until", -1.0))
        stance = self._fight_or_flight(world, a)
        if stance == "fight":
            return False                      # yerinde durup çatışır
        if stance == "flight" and (m.get("plan") or (None,))[0] == "attack":
            self._end_attack(world, a)        # saldırdığı hedef ağır geldi: vazgeç
            return True
        if stance == "flight" and now - a.last_hit < 0.8:
            return not fleeing                # ateş altında: hemen kaç (zaten kaçıyorsa devam)
        if fleeing or now < m.get("flee_until", -1.0):
            return False                      # az önce kaçtı, yeni rotasına devam
        danger = self._police_danger(world, a)
        if danger <= 0:
            return False
        self._update_exposure(world, a)
        danger *= m["exposure"]
        ab = self.cfg["abort"]
        progress = a.activity.progress if a.state == ACTING else 0.0
        threshold = own(a, "flee_threshold", ab["threshold"])
        if a.state == ACTING and a.activity.data.get("legendary") \
                and ab["legendary_threshold"] is not None:
            threshold = ab["legendary_threshold"]     # büyük ganimet için daha çok risk alır
        pers = a.personality
        # kaybedecek ganimeti yoksa (sadece hapis riski) daha az korkar
        stake = 1.0 if (a.inv.carried_value > 0 or a.inv.keys or a.state == ACTING)             else ab["empty_handed_factor"]
        return (danger * stake * (1 - pers.risk_tolerance)
                - pers.patience * progress * ab["patience_hold"]) > threshold

    def _flee(self, world, a):
        hostile = self._hostile_to_me(world, a)
        if a.state == ACTING:
            robbery.abort_activity(world, a, "saldırı altında" if hostile else "polis göründü")
        police = [(x, y) for kind, x, y, t in a.memory.get("seen", {}).values() if kind == SEEN_POLICE]
        police += [(o.x, o.y) for o in hostile]
        if not police:
            return
        g = world.graph

        def clearance(nid):
            n = g.nodes[nid]
            return min(math.hypot(n.x - px, n.y - py) for px, py in police)

        here = clearance(world.plan_from(a))
        cands = [n.id for n in g.nodes.values() if n.kind in ("kavsak", "uc", "cikis")]
        world.rng.shuffle(cands)
        cands = cands[: self.cfg["flee"]["candidates"]] + list(world.exit_nodes)
        best = None
        max_d = self.cfg["flee"]["max_dist"]
        for nid in cands:
            d = self._dist(world, a, nid)
            if math.isinf(d) or d > max_d:
                continue
            score = clearance(nid) - 0.3 * d
            if best is None or score > best[0]:
                best = (score, nid)
        if best is None or clearance(best[1]) < here + self.cfg["flee"]["min_gain"]:
            return
        path = world.path_to(a, best[1])
        if path is None:
            return
        a.memory["plan"] = ("flee", None, best[1])
        a.memory["flee_until"] = world.time + self.cfg["flee"]["cooldown_sec"]
        a.memory["plan_label"] = "saldırgandan kaç" if hostile else "polisten kaç"
        world.log("flee", f"{a.name} {'saldırgandan' if hostile else 'polisi görüp'} kaçıyor", a)
        world.follow(a, path, "flee")

    # =================================================================
    # Hırsıza saldırı ve pusu
    # =================================================================
    def _win_prob(self, world, a, target) -> float:
        r = world.combat.predict_win(a, [], [target])
        k = self.cfg["attack"]["win_k"]
        return 1.0 if math.isinf(r) else r ** k / (1.0 + r ** k)

    def _attack_targets(self, world, a):
        """Saldırılabilir hırsızlar ve tahmini taşıdıkları: (hedef, tahmin)."""
        ic = self.cfg["inference"]
        now = world.time
        seen = a.memory.get("seen", {})
        intel = a.memory.get("intel", {})
        out = {}
        for oid, (kind, x, y, t) in seen.items():
            if kind != SEEN_THIEF or now - t > 1.5:
                continue                              # şu an gördüğü, sivil olmayan hırsız
            o = world.agent(oid)
            if not o.visible or o.team != THIEF:
                continue
            susp = intel.get(oid, {}).get("susp", 0.0)
            out[oid] = (o, ic["base_value"] + a.personality.aggression * susp)
        # banka/galeri soyan herkes duyar: konumu bilinen dolu hedef
        for venue, rid in world.alarms.items():
            if rid != a.id and rid not in out:
                o = world.agent(rid)
                out[rid] = (o, ic["base_value"] + a.personality.aggression
                            * world.rules.specs[venue].loot)
        return list(out.values())

    def _attack_option(self, world, a, o, est, h_self, worth_now, max_dist=None):
        ac = self.cfg["attack"]
        if est < ac["min_estimate"]:
            return None                       # boş olduğu tahmin edilen hedefe değmez
        d_line = math.hypot(o.x - a.x, o.y - a.y)
        if max_dist is None:
            # çatışma kuralı uzaktaki saldırıyı hemen iptal eder: menzile girmeden başlama
            max_dist = min(ac["max_target_dist"],
                           ac["start_margin"] * world.combat.cfg["thief_hostility"]["disengage_dist"])
        if d_line > max_dist:
            return None
        pw = self._win_prob(world, a, o)
        if pw < own(a, "min_win", ac["min_win"]):
            return None
        node = o.node if o.edge is None else o.next_node
        d = min(self._dist(world, a, node), d_line) if node is not None else d_line
        if math.isinf(d):
            return None
        T = d / a.speed + ac["fight_sec"]
        threat = 0.5 * (h_self + self._hazard_at(world, a, o.x, o.y))
        value_after = pw * self._worth(a, a.inv.carried_value + self._greedy(a, est))
        opt = self._finish(world, a, "attack", None, node if node is not None else a.node, T,
                           threat, value_after, worth_now)
        opt.score *= ac["pref_floor"] + a.personality.aggression
        opt.target = o.id
        opt.text = f"saldır: {o.name} (kazanma %{pw * 100:.0f})"
        return opt

    def _attack_options(self, world, a, h_self, worth_now):
        out = []
        for o, est in self._attack_targets(world, a):
            opt = self._attack_option(world, a, o, est, h_self, worth_now)
            if opt is not None:
                out.append(opt)
        return out

    def _start_attack(self, world, a, o: Option) -> None:
        tgt = world.agent(o.target)
        m = a.memory
        m["plan"] = o.key
        m["plan_label"] = o.label()
        m["next_steer"] = world.time
        pair = frozenset((a.id, tgt.id))
        if pair not in world.hostile_pairs:
            world.hostile_pairs.add(pair)
            world.log("attack", f"{a.name}, {tgt.name} üstüne saldırıyor", a)
        if not a.concealed:
            self._steer_attack(world, a, tgt.id)

    def _end_attack(self, world, a) -> None:
        plan = a.memory.get("plan")
        if plan and plan[0] == "attack":
            world.hostile_pairs.discard(frozenset((a.id, plan[1])))
            a.memory["plan"] = None

    def _steer_attack(self, world, a, tid) -> bool:
        tgt = world.agent(tid)
        if not tgt.visible or frozenset((a.id, tid)) not in world.hostile_pairs:
            return False
        if a.concealed:
            return True                       # pusudan ateş: yerinden kıpırdama
        cands = [n for n in (tgt.next_node, tgt.node) if n is not None]
        node = min(cands, key=lambda n: (self._dist(world, a, n), n))
        if a.state == MOVING and a.goal == node:
            return True
        if a.edge is None and a.node == node:
            a.wait_for(0.3)                   # hedef bu kavşağa geliyor: bekle
            a.memory["plan"] = ("attack", tid)
            return True
        path = world.path_to(a, node)
        if path is None:
            return False
        world.follow(a, path, "attack")
        a.memory["plan"] = ("attack", tid)
        return True

    def _ambush_spots(self, world):
        if self._spots is None or self._spots[0] is not world:
            g = world.graph
            spots = {}
            for e in world.exit_nodes:                       # çıkış yolları
                for nb, _ in g.adj[e]:
                    if g.nodes[nb].kind != "mekan":
                        spots[nb] = "exit"
            for v in g.venues:                               # satış noktaları
                if v.tur == "satis":
                    for c in v.connections:
                        spots.setdefault(c, "sale")
            for b in g.bridges:                              # köprü uçları
                for end in (int(x) for x in b.key.split("-")):
                    spots.setdefault(end, "bridge")
            self._spots = (world, sorted(spots.items()))
        return self._spots[1]

    def _ambush_options(self, world, a, h_self, worth_now):
        ab = self.cfg["ambush"]
        pers = a.personality
        pref = (ab["floor"] + pers.patience) * (ab["floor"] + pers.aggression)
        out = []
        for node, kind in self._ambush_spots(world):
            d = self._dist(world, a, node)
            if math.isinf(d) or d > ab["max_spot_dist"]:
                continue
            w = ab["spot_weights"][kind]
            if kind == "exit" and world.alarms:
                w *= ab["alarm_boost"]                        # banka soyuldu: herkes çıkışa koşacak
            travel = d / a.speed
            n = world.graph.nodes[node]
            hazard = self.base_hazard(a) + 0.5 * (h_self + self._hazard_at(world, a, n.x, n.y))
            score = ab["rate"] * w * pref * (30.0 / (30.0 + travel)) - hazard * worth_now
            names = {"exit": "çıkış yolunda", "sale": "satış noktasında", "bridge": "köprü ucunda"}
            out.append(Option("ambush", None, node, score, score, travel + ab["wait_sec"], 0.0,
                              text=f"pusu kur: {names[kind]} ({node})"))
        return out

    def _ambush_check(self, world, a) -> None:
        """Pusudayken menzile giren hedefe ateş açıp açmayacağına karar verir."""
        rng = world.combat.range(a)
        h_self = self._hazard_at(world, a, a.x, a.y)
        worth_now = self._worth(a, a.inv.carried_value)
        best = None
        for o, est in self._attack_targets(world, a):
            if math.hypot(o.x - a.x, o.y - a.y) > rng:
                continue
            opt = self._attack_option(world, a, o, est, h_self, worth_now, max_dist=rng)
            if opt is not None and opt.gain > 0 and (best is None or opt.score > best.score):
                best = opt
        if best is not None:
            self._start_attack(world, a, best)
