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
    # Davranış değerleri: None ise config/ai_thief.json'daki ortak değer kullanılır
    commitment: float | None = None        # plandan vazgeçme eşiği (switch_margin)
    flee_threshold: float | None = None    # polisten kaçma eşiği (abort.threshold)
    min_win: float | None = None           # saldırı için en az kazanma ihtimali
    fear_floor: float | None = None        # dolu cep korkusunun tabanı
    power_trust: float | None = None       # güçlendikçe korkunun ne kadar hızlı azaldığı

    def short(self) -> str:
        return (f"risk {self.risk_tolerance:.1f}  saldırganlık {self.aggression:.1f}  "
                f"sabır {self.patience:.1f}  açgözlülük {self.greed:.1f}")


TRAITS = ("risk_tolerance", "aggression", "patience", "greed")
HABITS = ("commitment", "flee_threshold", "min_win", "fear_floor", "power_trust")


def thief_roster(cfg: dict) -> list[ThiefPersonality]:
    """personalities.json'dan kadro listesi (sıra: roster sırası)."""
    types = cfg["thief_types"]
    out = []
    for name, count in cfg["thief_roster"].items():
        if name not in types:
            raise ValueError(f"personalities.json: roster'daki '{name}' thief_types'ta yok")
        v = types[name]
        for _ in range(int(count)):
            out.append(ThiefPersonality(name, **{k: float(v[k]) for k in TRAITS},
                                        **{k: float(v[k]) for k in HABITS if v.get(k) is not None}))
    return out


@dataclass(frozen=True)
class PolicePersonality:
    type_name: str
    chase: float            # kovalama isteği
    hold_exit: float        # çıkış tutma isteği
    risk_tolerance: float
    # Davranış değerleri: None ise config/ai_police.json'daki ortak değer kullanılır
    commitment: float | None = None        # plandan vazgeçme eşiği (switch_margin)
    patrol_rate: float | None = None       # devriyenin puanı (patrol.rate)
    crowd_penalty: float | None = None     # başkasının kovaladığı hırsıza gitme isteksizliği

    def short(self) -> str:
        return (f"kovalama {self.chase:.1f}  çıkış tutma {self.hold_exit:.1f}  "
                f"risk {self.risk_tolerance:.1f}")


POLICE_TRAITS = ("chase", "hold_exit", "risk_tolerance")
POLICE_HABITS = ("commitment", "patrol_rate", "crowd_penalty")


def own(a, habit: str, default: float) -> float:
    """Karakterin kendi davranış değeri; yoksa takımının ortak ayarı."""
    v = getattr(a.personality, habit)
    return default if v is None else v


def police_roster(cfg: dict) -> list[PolicePersonality]:
    types = cfg["police_types"]
    out = []
    for name, count in cfg["police_roster"].items():
        if name not in types:
            raise ValueError(f"personalities.json: roster'daki '{name}' police_types'ta yok")
        v = types[name]
        for _ in range(int(count)):
            out.append(PolicePersonality(name, **{k: float(v[k]) for k in POLICE_TRAITS},
                                         **{k: float(v[k]) for k in POLICE_HABITS
                                            if v.get(k) is not None}))
    return out
