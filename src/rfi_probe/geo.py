"""Мінімальна геометрія: розбір футпринту та точка в полігоні (без залежностей)."""

from __future__ import annotations

import re

_PAIR_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


def parse_ring(footprint: str) -> list[tuple[float, float]]:
    """Перше кільце WKT-футпринту як [(lon, lat), ...]. Порожній список, якщо не вдалося."""
    text = footprint or ""
    # Беремо лише перший набір дужок (зовнішнє кільце першого полігона).
    start = text.find("((")
    if start == -1:
        return []
    end = text.find(")", start)
    body = text[start + 2 : end if end != -1 else None]
    ring = [(float(a), float(b)) for a, b in _PAIR_RE.findall(body)]
    ring = [(x, y) for x, y in ring if -180 <= x <= 180 and -90 <= y <= 90]
    return ring if len(ring) >= 4 else []


def point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if (y1 > lat) != (y2 > lat):
            x_cross = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_cross:
                inside = not inside
    return inside
