"""Hırsızın taşıdıkları ve istatistikleri."""
from __future__ import annotations

from dataclasses import dataclass, field

RARE = "rare"
LEGENDARY = "legendary"


@dataclass(frozen=True)
class Key:
    kind: str                 # RARE | LEGENDARY
    venue: str | None = None  # rare key hangi mekanın kasasını açar

    def label(self) -> str:
        return f"Rare key ({self.venue})" if self.kind == RARE else "Legendary key"


@dataclass
class Inventory:
    goods: float = 0.0        # eşya ganimeti (satılmalı)
    cash: float = 0.0         # taşınan para (çıkışta güvene alınır)
    banked: float = 0.0       # güvendeki, harcanabilir para
    keys: list[Key] = field(default_factory=list)
    combo: int = 0            # son satıştan beri soygun sayısı

    # istatistikler (denge testi için)
    total_banked: float = 0.0
    robberies: int = 0
    aborted: int = 0
    vaults: int = 0
    legendary_robberies: int = 0
    legendary_tries: dict = field(default_factory=dict)  # banka/galeri adı -> başlanan soygun
    legendary_wins: dict = field(default_factory=dict)   # banka/galeri adı -> biten soygun
    sales: int = 0
    sold_value: float = 0.0
    keys_found: int = 0

    # para muhasebesi: her giriş/çıkış kayıtlı (testler korunumu kontrol eder)
    cash_income: float = 0.0    # nakit olarak eline geçen her şey (satış, kasa, banka, yarım işler)
    goods_income: float = 0.0   # eşya olarak eline geçen her şey
    goods_sold: float = 0.0     # satılan eşyanın (bonussuz) değeri
    goods_lost: float = 0.0     # kaybedilen eşya (çıkışta bırakma, tutuklanma, ölüm)
    cash_lost: float = 0.0      # kaybedilen nakit (tutuklanma, ölüm)
    keys_lost: int = 0

    # çatışma / kayıp istatistikleri
    arrested: int = 0           # hırsız: kaç kez tutuklandı
    arrests: int = 0            # polis: kaç tutuklama yaptı
    arrest_income: float = 0.0  # polis: tutuklamalardan kazanç
    defeated: int = 0           # polis: kaç kez yenildi
    police_beaten: int = 0      # hırsız: kaç polisi yendi
    lost_to_police: float = 0.0 # hırsız: tutuklanınca kaybettiği (goods+cash)
    kills: int = 0              # hırsız: kaç hırsız öldürdü
    deaths: int = 0             # hırsız: kaç kez öldü
    loot_taken: float = 0.0     # hırsız: öldürdüklerinden aldığı (goods+cash)
    ambushes: int = 0           # hırsız: kaç pusu ateşi açtı

    # ekonomi
    spent: float = 0.0          # level ve ekipmana harcanan (total_banked'e dahil)
    purchases: list = field(default_factory=list)   # (zaman, tür, level, fiyat)
    level_times: dict = field(default_factory=dict) # level -> ulaşılan zaman

    @property
    def carried_value(self) -> float:
        return self.goods + self.cash

    def has_key(self, kind: str, venue: str | None = None) -> Key | None:
        for k in self.keys:
            if k.kind == kind and (venue is None or k.venue == venue):
                return k
        return None
