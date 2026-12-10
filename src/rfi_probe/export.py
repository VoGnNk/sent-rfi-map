"""Експорт для сайту: точки перевірки та контури ЗАВАНТАЖЕНИХ сцен (супутник, дата, розмір)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .geo import parse_ring, point_in_ring
from .locations import Location


def build_scenes(img_dir: Path, points: list[Location]) -> dict:
    scenes = []
    dirs = sorted(p for p in img_dir.iterdir() if p.is_dir()) if img_dir.is_dir() else []
    for d in dirs:
        tifs = [t for t in d.glob("*.tif*") if t.suffix in (".tif", ".tiff")]  # без незавершених .part
        meta_path = d / "product.json"
        if not meta_path.is_file():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        size = sum(t.stat().st_size for t in tifs) or int(meta.get("size_bytes", 0))
        if not tifs and not size:
            continue  # ні файлу, ні запису про розмір: сцену не завантажували
        ring = parse_ring(meta.get("footprint", ""))
        if not ring:
            continue
        start = str(meta.get("start", ""))
        scenes.append(
            {
                "id": d.name,
                "sat": d.name[:3],
                "start": start,
                "pass": "AM" if start[11:13] < "12" else "PM",
                "size_gb": round(size / 1024**3, 2),
                "on_disk": bool(tifs),
                "ring": [[lat, lon] for lon, lat in ring],
                "points": [p.id for p in points if point_in_ring(p.lon, p.lat, ring)],
            }
        )
    scenes.sort(key=lambda s: s["start"])
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "points": [asdict(p) for p in points],
        "scenes": scenes,
    }


def write_dataset(dataset: dict, out_path: Path, allowed_root: Path) -> None:
    out = out_path.resolve()
    if allowed_root.resolve() not in out.parents:
        raise ValueError("Файл експорту має лежати всередині проєкту")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dataset, ensure_ascii=False, indent=1), encoding="utf-8")
