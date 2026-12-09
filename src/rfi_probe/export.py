"""Експорт у JSON для сайту: сцени (контур + метрики) і локації."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .geo import parse_ring, point_in_ring
from .locations import Location
from .report import read_meta
from .rfi_parser import parse_rfi_file

DISCLAIMER = (
    "Це радіозавади C-діапазону (переважно радари), виявлені в RFI-анотаціях Sentinel-1. "
    "Це НЕ пряма карта РЕБ і не завади GNSS. Контур показує всю сцену (~250 км), "
    "а не місце джерела. Пороги значень не відомі, порівнюй відносно контролю."
)


def build_dataset(raw_dir: Path, locations: list[Location]) -> dict:
    scenes = []
    for product_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        meta = read_meta(product_dir)
        ring = parse_ring(meta.get("footprint", ""))
        if not ring:
            continue
        pols: dict[str, dict] = {}
        for xml_path in sorted(product_dir.glob("*.xml")):
            try:
                rep = parse_rfi_file(xml_path)
            except Exception as exc:
                print(f"Пропущено {xml_path.name}: {type(exc).__name__}")
                continue
            if rep.polarisation in ("VV", "VH", "HH", "HV"):
                pols[rep.polarisation] = rep.to_dict()
        if not pols:
            continue
        scenes.append(
            {
                "id": product_dir.name,
                "start": meta.get("start", ""),
                "ring": [[lat, lon] for lon, lat in ring],
                "pol": pols,
                "locations": [l.id for l in locations if point_in_ring(l.lon, l.lat, ring)],
            }
        )
    scenes.sort(key=lambda s: s["start"])
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disclaimer": DISCLAIMER,
        "locations": [asdict(l) for l in locations],
        "scenes": scenes,
    }


def write_dataset(dataset: dict, out_path: Path, allowed_root: Path) -> None:
    out = out_path.resolve()
    if allowed_root.resolve() not in out.parents:
        raise ValueError("Файл експорту має лежати всередині проєкту")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dataset, ensure_ascii=False, indent=1), encoding="utf-8")
