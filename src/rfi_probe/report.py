"""Зведення в CSV: по одному рядку на RFI-файл (поляризацію) кожної сцени."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from .rfi_parser import parse_rfi_file

_PAIR_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")

COLUMNS = [
    "product", "start", "pol", "mitigation", "n_noise", "n_detected", "det_fraction",
    "max_kl", "max_fisher_z", "max_psd", "n_burst", "ratio_median", "ratio_max",
    "min_lon", "min_lat", "max_lon", "max_lat",
]


def footprint_bounds(footprint: str) -> tuple[float, float, float, float] | None:
    """Груба рамка (min_lon, min_lat, max_lon, max_lat) з WKT-рядка футпринту."""
    pairs = [(float(a), float(b)) for a, b in _PAIR_RE.findall(footprint or "")]
    pairs = [(x, y) for x, y in pairs if -180 <= x <= 180 and -90 <= y <= 90]
    if not pairs:
        return None
    xs, ys = zip(*pairs)
    return min(xs), min(ys), max(xs), max(ys)


def read_meta(product_dir: Path) -> dict:
    meta_path = product_dir / "product.json"
    return json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}


def summarize(raw_dir: Path, out_csv: Path) -> int:
    rows = []
    for product_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        meta = read_meta(product_dir)
        bounds = footprint_bounds(meta.get("footprint", ""))
        for xml_path in sorted(product_dir.glob("*.xml")):
            try:
                rep = parse_rfi_file(xml_path)
            except Exception as exc:  # зіпсований/ворожий XML не повинен валити весь прогін
                print(f"Пропущено {xml_path.name}: {type(exc).__name__}")
                continue
            row = rep.to_dict()
            row.update(
                product=product_dir.name,
                start=meta.get("start", ""),
                min_lon=bounds[0] if bounds else "",
                min_lat=bounds[1] if bounds else "",
                max_lon=bounds[2] if bounds else "",
                max_lat=bounds[3] if bounds else "",
            )
            row["pol"] = row.pop("polarisation")
            rows.append(row)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
