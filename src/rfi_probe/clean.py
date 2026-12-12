"""«Очищений» шар: віднімаємо від надлишку те, що для цього місця і цього треку є звичайним.

Для кожного треку (супутник + відносна орбіта) і кожної комірки землі 0.1° беремо МЕДІАНУ надлишку за всі знімки
цього треку: це «статика» (поверхня, кут падіння, апаратний візерунок, що повторюється при тій самій геометрії).
Від надлишку кожного пікселя віднімаємо статику його місця, лишається те, що відхилилось саме в цей день.

Працює без tiff: з уже збережених сіток (data/grids) і червоних шарів (_band.png), з яких значення відновлюються
за прозорістю (1.5 дБ і менше: прозоро; 9.5 дБ і більше: суцільно).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from .config import project_root
from .scenegeo import GRIDS, cell_id, geolocate, load_scene, track_of

CELL = 0.1
MIN_SCENES = 4        # мінімум знімків треку, щоб вважати статику комірки надійною
MIN_TRACK_SCENES = 6  # менше знімків у треку: не чистимо (статики нема)
WIN = 12.0


def build_static() -> dict[str, dict]:
    """{трек: {"cells": {id комірки: медіана, дБ}, "fallback": медіана по треку, "scenes": кількість}}"""
    per_track: dict[str, list[tuple[np.ndarray, np.ndarray]]] = {}
    for p in sorted(GRIDS.glob("*.npz")):
        sc = load_scene(p)
        if sc is None:
            continue
        g = geolocate(sc)
        if g is None:
            continue
        ex = np.clip(sc["ex"], -WIN, WIN)
        ids = cell_id(g[1], g[0], CELL).ravel()
        v = ex.ravel()
        ok = np.isfinite(v)
        uniq, inv = np.unique(ids[ok], return_inverse=True)
        means = np.bincount(inv, weights=v[ok]) / np.bincount(inv)
        per_track.setdefault(track_of(sc["id"]), []).append((uniq, means))
    out = {}
    for trk, lst in per_track.items():
        by_cell: dict[int, list[float]] = {}
        for uniq, means in lst:
            for c, m in zip(uniq.tolist(), means.tolist()):
                by_cell.setdefault(c, []).append(m)
        cells = {c: float(np.median(v)) for c, v in by_cell.items() if len(v) >= MIN_SCENES}
        fb = float(np.median(list(cells.values()))) if cells else 0.0
        out[trk] = {"cells": cells, "fallback": fb, "scenes": len(lst)}
    return out


def _valid_mask(base: np.ndarray, min_run: int = 6) -> np.ndarray:
    """Піксель знімка валідний, якщо він не в провідній/хвостовій смузі нулів (так само, як на сайті)."""
    h, w = base.shape
    ok = np.ones((h, w), bool)
    nz = base > 0
    for y in range(h):
        row = nz[y]
        if not row.any():
            ok[y] = False
            continue
        first = int(np.argmax(row))
        last = w - 1 - int(np.argmax(row[::-1]))
        if first >= min_run:
            ok[y, :first] = False
        if w - 1 - last >= min_run:
            ok[y, last + 1:] = False
    return ok


def clean_item(loc_dir: Path, item: dict, statics: dict[str, dict]) -> dict | None:
    """Створює <base>_clean.png і повертає метрики очищеного шару або None, якщо чистити нема чим."""
    st = statics.get(track_of(item["id"]))
    if st is None or st["scenes"] < MIN_TRACK_SCENES:
        return None
    over = np.array(Image.open(loc_dir / item["overlay"]).convert("RGBA"))
    base = np.array(Image.open(loc_dir / item["image"]).convert("L"))
    n = over.shape[0]
    south, west, north, east = item["bounds"]
    lats = north - (np.arange(n)[:, None] / (n - 1)) * (north - south) * np.ones((1, n))
    lons = west + (np.arange(n)[None, :] / (n - 1)) * (east - west) * np.ones((n, 1))
    ids = cell_id(lats, lons, CELL)
    uniq, inv = np.unique(ids, return_inverse=True)
    stat = np.array([st["cells"].get(int(c), st["fallback"]) for c in uniq])[inv].reshape(ids.shape)

    alpha = over[..., 3].astype(np.float32)
    known = alpha > 0
    raw_max = item["window"].get("max_excess") or 9.5
    val = 1.5 + alpha / 200.0 * 8.0
    val = np.where(alpha >= 199, max(raw_max, 9.5), val)  # насичені піксели: беремо справжній максимум вікна
    clean = val - stat
    new_alpha = np.where(known, np.clip((clean - 1.5) / 8.0, 0, 1) * 200, 0).astype(np.uint8)
    out = over.copy()
    out[..., 3] = new_alpha
    clean_name = item["overlay"].replace("_band.png", "_clean.png")
    Image.fromarray(out, mode="RGBA").save(loc_dir / clean_name)

    valid = _valid_mask(base)
    nv = int(valid.sum())
    raw = item["window"]
    if nv == 0 or raw.get("mean_excess") is None:
        return {"overlay": clean_name, "cells_valid": 0, "mean_excess": None, "max_excess": None, "frac3": None,
                "frac6": None, "static_mean": None}
    mean_static = float(stat[valid].mean())
    c_known = clean[known & valid]
    return {
        "overlay": clean_name,
        "cells_valid": nv,
        "mean_excess": round(max(0.0, raw["mean_excess"] - mean_static), 4),
        "max_excess": round(float(c_known.max()) if c_known.size else max(0.0, (raw.get("max_excess") or 0) - mean_static), 4),
        "frac3": round(float(((clean > 3) & known & valid).sum() / nv), 4),
        "frac6": round(float(((clean > 6) & known & valid).sum() / nv), 4),
        "static_mean": round(mean_static, 3),
    }


def clean_all(log=print) -> int:
    """Додає до кожного знімка в кеші поля clean/overlay_clean і перебудовує index.json."""
    from .locations import load_locations
    from .pipeline import write_index

    root = project_root() / "web" / "public" / "data" / "images"
    statics = build_static()
    log(f"Треків зі статикою: {len(statics)} (знімків у треку: "
        + ", ".join(f"{k} {v['scenes']}" for k, v in sorted(statics.items())) + ")")
    done = skipped = 0
    for loc in load_locations():
        d = root / loc.id
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.json")):
            if p.name == "index.json":
                continue
            c = json.loads(p.read_text(encoding="utf-8"))
            item = c.get("item")
            if not item:
                continue
            res = clean_item(d, item, statics)
            if res is None:
                item.pop("clean", None)
                skipped += 1
            else:
                item["overlay_clean"] = res.pop("overlay")
                item["clean"] = res
                done += 1
            p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        write_index(loc, 20.0)
        log(f"  {loc.id}: готово")
    log(f"Очищено знімків: {done}, пропущено (замало знімків треку): {skipped}")
    return 0
