"""Price rounding. Formatting for display is the frontend's job (Intl.NumberFormat)."""
from __future__ import annotations

from math import floor, log10

CENTIMES_PER_DZD = 100


def round_price(value: float, digits: int = 3) -> int:
    """Round to 3 significant figures: 23,456 -> 23,500 and 2,483,120 -> 2,480,000.

    A model whose typical error is ~10% has no business showing every last unit,
    and significant figures work for JOD and IDR alike, unlike a fixed step.
    """
    if value <= 0:
        return 0
    step = 10 ** max(floor(log10(value)) - digits + 1, 0)
    return int(round(value / step) * step)


def dzd_to_million_centimes(price_dzd: float) -> float:
    """Algerian convention: 2,500,000 DZD is quoted as '250 millions' (of centimes)."""
    return price_dzd * CENTIMES_PER_DZD / 1_000_000
