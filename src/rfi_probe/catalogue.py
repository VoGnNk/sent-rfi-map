"""Пошук продуктів Sentinel-1 у каталозі OData (публічний, токен не потрібен).

Усі вхідні значення проходять валідацію до підстановки у $filter,
тому в запит не можна «протягнути» довільний текст.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

import requests

from .config import CATALOGUE_URL
from .http import safe_get

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,200}$")
# Дозволені типи продуктів у пошуку (значення підставляється у фільтр).
PRODUCT_TOKENS = frozenset({"IW_GRDH", "IW_SLC_", "EW_GRDM", "IW_RAW_"})

# Орієнтовний bbox Криму: (min_lon, min_lat, max_lon, max_lat)
CRIMEA_BBOX = (32.4, 44.3, 36.7, 46.2)


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    start: str
    footprint: str

    def __post_init__(self) -> None:
        if not UUID_RE.match(self.id):
            raise ValueError("Некоректний Id продукту")
        if not NAME_RE.match(self.name):
            raise ValueError("Некоректна назва продукту")


def validate_bbox(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    min_lon, min_lat, max_lon, max_lat = (float(v) for v in bbox)
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise ValueError("Некоректний bbox (lon: -180..180, lat: -90..90, min < max)")
    return min_lon, min_lat, max_lon, max_lat


def build_filter(
    bbox: tuple[float, float, float, float],
    start: date,
    end_exclusive: date,
    product_token: str = "IW_GRDH",
) -> str:
    if product_token not in PRODUCT_TOKENS:
        raise ValueError(f"Тип продукту має бути одним із {sorted(PRODUCT_TOKENS)}")
    if not isinstance(start, date) or not isinstance(end_exclusive, date) or start >= end_exclusive:
        raise ValueError("Потрібні дати start < end")
    if end_exclusive - start > timedelta(days=366):
        raise ValueError("Занадто широкий діапазон: розбий на запити до року")
    x0, y0, x1, y1 = validate_bbox(bbox)
    ring = f"{x0:.6f} {y0:.6f},{x1:.6f} {y0:.6f},{x1:.6f} {y1:.6f},{x0:.6f} {y1:.6f},{x0:.6f} {y0:.6f}"
    return (
        "Collection/Name eq 'SENTINEL-1'"
        f" and contains(Name,'{product_token}')"
        " and not contains(Name,'_COG')"  # COG-копії дублюють сцену; структура вузлів інша/не перевірена
        f" and ContentDate/Start ge {start.isoformat()}T00:00:00.000Z"
        f" and ContentDate/Start lt {end_exclusive.isoformat()}T00:00:00.000Z"
        f" and OData.CSC.Intersects(area=geography'SRID=4326;POLYGON(({ring}))')"
    )


def search(
    session: requests.Session,
    bbox: tuple[float, float, float, float],
    start: date,
    end_exclusive: date,
    limit: int = 20,
    product_token: str = "IW_GRDH",
) -> list[Product]:
    if not 1 <= limit <= 1000:
        raise ValueError("limit має бути 1..1000")
    params = {
        "$filter": build_filter(bbox, start, end_exclusive, product_token),
        "$orderby": "ContentDate/Start asc",
        "$top": str(min(limit, 1000)),
    }
    out: list[Product] = []
    url: str | None = CATALOGUE_URL
    while url and len(out) < limit:
        payload = safe_get(session, url, params=params).json()
        for item in payload.get("value", []):
            out.append(
                Product(
                    id=item["Id"],
                    name=item["Name"],
                    start=(item.get("ContentDate") or {}).get("Start", ""),
                    footprint=item.get("Footprint", ""),
                )
            )
            if len(out) >= limit:
                break
        url = payload.get("@odata.nextLink") or payload.get("@OData.nextLink")
        params = None  # nextLink уже містить параметри; хост перевіряється в safe_get
    return out
