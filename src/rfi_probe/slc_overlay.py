"""Шар завад за SLC для дат, для яких скачано комплексні дані.

Для кожного рядка SLC (analysis/slc_full.py) відомий надлишок «підлоги» E(y). Через сітку геоприв'язки кожен піксель вікна точки
відображається в (рядок, відлік) підсмуги, і піксель отримує E свого рядка. Завада не залежить від поверхні (море, поле, місто),
тому цей шар не чутливий до хвилювання й вегетації, на відміну від детектора по GRD.

Порядок команд: analysis/slc_full.py -> detect-stack -> slc-overlay (він перезаписує шар і метрики для SLC-дат).
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np

from .config import data_dir, project_root
from .locations import Location
from .slc import fit_inverse_geo, load_geogrid
from . import stack

LO, HI = 4.0, 10.0  # дБ над звичайною підлогою: прозоро до LO, майже суцільно від HI


def slc_dates() -> list[str]:
    return sorted({Path(p).name.split("_")[5][:8] for p in glob.glob(str(data_dir() / "slc" / "*.SAFE"))})


def project_excess(date: str, bounds, loc: Location, n: int = 800) -> tuple[np.ndarray, list]:
    """Карта E (дБ) для вікна: NaN там, де вікно поза SLC-сценою. Також повертає опис підсмуг."""
    safe = next((data_dir() / "slc").glob(f"*_{date}T*.SAFE"), None)
    lat0, lon0, lat1, lon1 = bounds
    lats = np.linspace(lat1, lat0, n)[:, None] * np.ones((1, n))
    lons = np.ones((n, 1)) * np.linspace(lon0, lon1, n)[None, :]
    out = np.full((n, n), np.nan, np.float32)
    info = []
    for iw in ("iw1", "iw2", "iw3"):
        npz = data_dir() / "analysis" / "slc" / f"{date}_{iw}.npz"
        if not npz.exists():
            continue
        z = np.load(npz)
        E, c0, c1 = (z["Ec"] if "Ec" in z.files else z["E"]), int(z["c0"]), int(z["c1"])
        if "geo_lat" in z.files:  # геоприв'язка збережена в ознаках: SAFE уже можна не тримати
            g = {"line": z["geo_line"], "pixel": z["geo_pixel"], "lat": z["geo_lat"], "lon": z["geo_lon"]}
        elif safe is not None:
            g = load_geogrid(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
        else:
            continue
        fit = fit_inverse_geo(g, loc.lat, loc.lon)
        if fit is None:
            continue
        fn, rl, rp = fit
        y, x = fn(lats, lons)
        ok = (y >= 0) & (y < len(E) - 1) & (x >= c0) & (x < c1)
        yi = np.clip(np.rint(y).astype(int), 0, len(E) - 1)
        sel = ok & np.isnan(out)
        out[sel] = E[yi][sel]
        info.append({"iw": iw, "cover": round(float(ok.mean()), 3)})
    return out, info


def apply(loc: Location, log=print) -> int:
    """Перезаписує шар і метрики знімків точки, для яких є SLC. Позначає їх: item['detector']='slc', item['slc']."""
    from .pipeline import write_index

    root = project_root() / "web" / "public" / "data" / "images" / loc.id
    caches = {}
    for p in root.glob("*.json"):
        if p.name != "index.json":
            it = json.loads(p.read_text(encoding="utf-8")).get("item")
            if it:
                caches[it["id"]] = p
    done = 0
    for date in slc_dates():
        iso = f"{date[:4]}-{date[4:6]}-{date[6:]}"
        for name, cache in caches.items():
            c = json.loads(cache.read_text(encoding="utf-8"))
            item = c["item"]
            if not item["start"].startswith(iso):
                continue
            wf = stack.windows_dir(loc) / f"{name}.npz"
            if not wf.exists():
                continue
            z = np.load(wf)
            E, info = project_excess(date, tuple(z["bounds"]), loc)
            db = z["db"].astype(np.float32)
            if not np.isfinite(E).any():
                log(f"  {iso} {name[:30]}: SLC не покриває вікно, пропускаю")
                continue
            e = np.where(np.isfinite(db), E, np.nan)
            stack._overlay_png(e, db, root / item["overlay"], lo=LO, hi=HI)
            item.setdefault("window_old", item["window"])
            item["window"] = stack._metrics(e, db)
            item["detector"] = "slc"
            item["slc"] = {"coverage": round(float(np.isfinite(e).mean()), 3), "swaths": info}
            for k in ("clean", "overlay_clean"):
                item.pop(k, None)
            stack._write_retry(cache, json.dumps(c, ensure_ascii=False))
            log(f"  {iso} {name[:36]}: шар за SLC, покриття {item['slc']['coverage']:.2f}, середнє {item['window']['mean_excess']} дБ")
            done += 1
    write_index(loc, stack.HALF_KM)
    return done
