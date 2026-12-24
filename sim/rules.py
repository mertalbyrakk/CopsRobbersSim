"""Soygun kuralları: mekan değerleri, bekleme süreleri, kombo, ısınma (pygame yok)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import CityGraph


@dataclass(frozen=True)
class VenueSpec:
    name: str
    rob_sec: float
    loot: float
    requires_legendary: bool = False
    rare_key_p: float = 0.0
    vault_sec: float = 0.0
    vault_cash: float = 0.0
    vault_legendary_p: float = 0.0

    @property
    def has_vault(self) -> bool:
        return self.vault_sec > 0 and not self.requires_legendary


@dataclass
class VenueState:
    """Bir mekanın çalışma anındaki durumu."""
    name: str
    robber: int | None = None                     # şu an soyan hırsız
    last_robbed_at: float = -1e9                  # son soygunun bitiş zamanı
    last_by: dict[int, float] = field(default_factory=dict)   # hırsız -> son soygun zamanı
    recent: list[float] = field(default_factory=list)          # ısınma kuralı için


class Rules:
    def __init__(self, rules_cfg: dict, venues_cfg: dict, graph: CityGraph):
        self.cfg = rules_cfg
        self.specs: dict[str, VenueSpec] = {}
        for name, v in venues_cfg["venues"].items():
            if name not in graph.venue_by_name:
                raise ValueError(f"venues.json: '{name}' graf dosyasında yok")
            self.specs[name] = VenueSpec(
                name=name, rob_sec=float(v["rob_sec"]), loot=float(v["loot"]),
                requires_legendary=v.get("requires") == "legendary",
                rare_key_p=float(v.get("rare_key_p", 0.0)),
                vault_sec=float(v.get("vault_sec", 0.0)),
                vault_cash=float(v.get("vault_cash", 0.0)),
                vault_legendary_p=float(v.get("vault_legendary_p", 0.0)),
            )
        self.vault_venues = sorted(n for n, s in self.specs.items() if s.has_vault)
        self.legendary_venues = sorted(n for n, s in self.specs.items() if s.requires_legendary)
        self.small_venues = sorted(n for n, s in self.specs.items() if not s.requires_legendary)
        cd = rules_cfg["cooldowns"]
        self.cd_other = float(cd["other_thieves_sec"])
        self.cd_same = float(cd["same_thief_sec"])
        self.combo_table = sorted((int(n), float(b)) for n, b in rules_cfg["combo_bonus"])
        self.heat = rules_cfg["heat_rule"]

    # --- kombo ----------------------------------------------------------
    def combo_bonus(self, combo: int) -> float:
        bonus = 0.0
        for need, b in self.combo_table:
            if combo >= need:
                bonus = b
        return bonus

    # --- bekleme süreleri -----------------------------------------------
    def cooldown_left(self, st: VenueState, agent_id: int, now: float) -> float:
        """Bu hırsızın mekanı tekrar soyabilmesi için kalan süre (0 = soyulabilir)."""
        left = 0.0
        mine = st.last_by.get(agent_id)
        if mine is not None:
            left = max(left, self.cd_same - (now - mine))
        if mine is None or st.last_robbed_at > mine:
            # başkası soydu: 20 sn kuralı
            left = max(left, self.cd_other - (now - st.last_robbed_at))
        return max(0.0, left)

    def heat_factor(self, st: VenueState, now: float) -> float:
        if not self.heat["enabled"]:
            return 1.0
        st.recent = [t for t in st.recent if now - t <= self.heat["window_sec"]]
        f = self.heat["loot_factor_per_recent"] ** len(st.recent)
        return max(self.heat["min_factor"], f)
