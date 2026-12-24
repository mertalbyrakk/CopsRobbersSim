"""Kişilik değerleri (0-1). Kural tabanlı yapay zeka bunları okur; evrim bunları değiştirir."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThiefPersonality:
    type_name: str
    risk_tolerance: float
    aggression: float
    patience: float
    greed: float

    def short(self) -> str:
        return (f"risk {self.risk_tolerance:.1f}  saldırganlık {self.aggression:.1f}  "
                f"sabır {self.patience:.1f}  açgözlülük {self.greed:.1f}")


def thief_roster(cfg: dict) -> list[ThiefPersonality]:
    """personalities.json'dan kadro listesi (sıra: roster sırası)."""
    types = cfg["thief_types"]
    out = []
    for name, count in cfg["thief_roster"].items():
        if name not in types:
            raise ValueError(f"personalities.json: roster'daki '{name}' thief_types'ta yok")
        v = types[name]
        for _ in range(int(count)):
            out.append(ThiefPersonality(name, float(v["risk_tolerance"]), float(v["aggression"]),
                                        float(v["patience"]), float(v["greed"])))
    return out


@dataclass(frozen=True)
class PolicePersonality:
    type_name: str
    chase: float            # kovalama isteği
    hold_exit: float        # çıkış tutma isteği
    risk_tolerance: float

    def short(self) -> str:
        return (f"kovalama {self.chase:.1f}  çıkış tutma {self.hold_exit:.1f}  "
                f"risk {self.risk_tolerance:.1f}")


def police_roster(cfg: dict) -> list[PolicePersonality]:
    types = cfg["police_types"]
    out = []
    for name, count in cfg["police_roster"].items():
        if name not in types:
            raise ValueError(f"personalities.json: roster'daki '{name}' police_types'ta yok")
        v = types[name]
        for _ in range(int(count)):
            out.append(PolicePersonality(name, float(v["chase"]), float(v["hold_exit"]),
                                         float(v["risk_tolerance"])))
    return out
