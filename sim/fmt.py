"""Metin biçimlendirme yardımcıları."""


def money(v: float) -> str:
    """12000 -> '12.000 $'"""
    return f"{v:,.0f}".replace(",", ".") + " $"
