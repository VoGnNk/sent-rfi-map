"""Список локацій (config/locations.json) з валідацією."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .config import project_root

ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")
KINDS = ("target", "control")


@dataclass(frozen=True)
class Location:
    id: str
    name: str
    lat: float
    lon: float
    kind: str
    note: str = ""
    event: str = ""  # необов'язкова дата події YYYY-MM-DD для порівняння до/після

    def bbox(self, half_deg: float = 0.05) -> tuple[float, float, float, float]:
        """Малий bbox навколо точки (≈5 км), для пошуку сцен, що її накривають."""
        return (self.lon - half_deg, self.lat - half_deg, self.lon + half_deg, self.lat + half_deg)


def load_locations(path: Path | None = None) -> list[Location]:
    path = path or project_root() / "config" / "locations.json"
    items = json.loads(path.read_text(encoding="utf-8"))
    out: list[Location] = []
    seen: set[str] = set()
    for it in items:
        loc = Location(
            id=str(it["id"]),
            name=str(it["name"])[:120],
            lat=float(it["lat"]),
            lon=float(it["lon"]),
            kind=str(it["kind"]),
            note=str(it.get("note", ""))[:300],
            event=str(it.get("event", "")),
        )
        if loc.event:
            date.fromisoformat(loc.event)  # некоректна дата -> ValueError
        if not ID_RE.match(loc.id) or loc.id in seen:
            raise ValueError(f"Некоректний або дубльований id локації: {loc.id!r}")
        if loc.kind not in KINDS or not (-90 <= loc.lat <= 90 and -180 <= loc.lon <= 180):
            raise ValueError(f"Некоректна локація: {loc.id}")
        seen.add(loc.id)
        out.append(loc)
    return out
