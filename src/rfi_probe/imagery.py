"""Аналіз самих знімків Sentinel-1 GRD: геоприв'язка за GCP, вирізка навколо точки, пошук смуг RFI.

Модель завади (ПРОТОТИП, пороги не калібровані):
  RFI у GRD виглядає як окремі азимутні рядки (рядки зображення), аномально яскраві на частині
  дальності. Тому зображення ділиться на блоки по дальності (колонках), для кожного рядка
  рахується середня інтенсивність у блоці, віднімається повільний тренд уздовж азимуту
  (ковзна медіана), і рядки з великим додатним відхиленням (робастний z-бал) позначаються.
НЕ ВІДОМО: чи це завада, чи справжні яскраві об'єкти (береги, споруди, кораблі), що лягли
на один рядок. Тому висновки потрібно підтверджувати оком і порівнянням «до/після».
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

POLY_DEG = 3
TIEPOINT_TAG = 33922  # GeoTIFF ModelTiepointTag: (I, J, K, X, Y, Z) * N


def _terms(x: np.ndarray, y: np.ndarray, deg: int = POLY_DEG) -> np.ndarray:
    cols = [x**i * y**j for i in range(deg + 1) for j in range(deg + 1 - i)]
    return np.stack(cols, axis=-1)


@dataclass
class GeoMap:
    """Поліноміальна відповідність (lon, lat) <-> (col, row) за GCP сцени."""

    lon0: float
    lat0: float
    to_pix: np.ndarray  # (nterms, 2): (col, row)
    shape: tuple[int, int]  # (rows, cols)
    rms_px: float

    def to_pixel(self, lon, lat):
        t = _terms(np.asarray(lon) - self.lon0, np.asarray(lat) - self.lat0)
        out = t @ self.to_pix
        return out[..., 0], out[..., 1]  # col, row


def read_geomap(path: Path) -> GeoMap:
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        tag = page.tags.get(TIEPOINT_TAG)
        if tag is None:
            raise ValueError("У TIFF немає GCP (ModelTiepointTag)")
        pts = np.asarray(tag.value, dtype=np.float64).reshape(-1, 6)
        shape = (int(page.shape[0]), int(page.shape[1]))
    col, row, lon, lat = pts[:, 0], pts[:, 1], pts[:, 3], pts[:, 4]
    lon0, lat0 = float(lon.mean()), float(lat.mean())
    a = _terms(lon - lon0, lat - lat0)
    coef, *_ = np.linalg.lstsq(a, np.stack([col, row], axis=1), rcond=None)
    pred = a @ coef
    rms = float(np.sqrt(np.mean((pred - np.stack([col, row], axis=1)) ** 2)))
    if rms > 30:  # >300 м: геоприв'язка ненадійна
        raise ValueError(f"Погана геоприв'язка: RMS {rms:.1f} px")
    return GeoMap(lon0, lat0, coef, shape, rms)


def open_array(path: Path) -> np.ndarray:
    try:
        return tifffile.memmap(path)
    except Exception:
        return tifffile.imread(path)


def _boxmean(a: np.ndarray, k: int) -> np.ndarray:
    """Середнє k x k (інтегральне зображення), для зменшення спекла."""
    if k <= 1:
        return a
    pad = k // 2
    p = np.pad(a, pad, mode="edge")
    c = np.cumsum(np.cumsum(p, axis=0, dtype=np.float64), axis=1, dtype=np.float64)
    c = np.pad(c, ((1, 0), (1, 0)))
    h, w = a.shape
    s = c[k : k + h, k : k + w] - c[0:h, k : k + w] - c[k : k + h, 0:w] + c[0:h, 0:w]
    return (s / (k * k)).astype(np.float32)


@dataclass
class Window:
    db: np.ndarray       # (n, n) дБ, NaN = немає даних; північ угорі
    row_idx: np.ndarray  # (n, n) рядок вихідного знімка
    col_idx: np.ndarray  # (n, n) колонка вихідного знімка
    bounds: tuple[float, float, float, float]  # (south, west, north, east)
    coverage: float = 1.0  # частка вікна, що лежить у сцені (0..1)


def northup_window(arr: np.ndarray, gm: GeoMap, lat: float, lon: float,
                   half_km: float = 20.0, px_m: float = 50.0, min_inside: float = 0.25) -> Window | None:
    n = int(2 * half_km * 1000 / px_m)
    dlat = half_km / 111.32
    dlon = half_km / (111.32 * math.cos(math.radians(lat)))
    lons = np.linspace(lon - dlon, lon + dlon, n)
    lats = np.linspace(lat + dlat, lat - dlat, n)
    lon_g, lat_g = np.meshgrid(lons, lats)
    col, row = gm.to_pixel(lon_g, lat_g)
    rows, cols = gm.shape
    inside = (col >= 0) & (col < cols - 1) & (row >= 0) & (row < rows - 1)
    if inside.mean() < min_inside:
        return None  # вікно майже не лежить у сцені (частково поза нею: нормально, там NaN)
    ri = np.clip(np.rint(row), 0, rows - 1).astype(np.int64)
    ci = np.clip(np.rint(col), 0, cols - 1).astype(np.int64)
    r0, r1 = int(ri.min()), int(ri.max()) + 1
    c0, c1 = int(ci.min()), int(ci.max()) + 1
    sub = np.asarray(arr[r0:r1, c0:c1], dtype=np.float32)
    inten = _boxmean(sub * sub, 5)  # інтенсивність, згладжена 5x5
    vals = inten[ri - r0, ci - c0]
    nodata = (sub[ri - r0, ci - c0] <= 0) | ~inside
    db = 10.0 * np.log10(np.maximum(vals, 1e-3))
    db[nodata] = np.nan
    return Window(db, ri, ci, (lat - dlat, lon - dlon, lat + dlat, lon + dlon), float(inside.mean()))


def window_png(w: Window, path: Path) -> None:
    d = w.db
    ok = np.isfinite(d)
    if not ok.any():
        raise ValueError("Порожнє вікно")
    lo, hi = np.percentile(d[ok], [2, 98])
    g = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
    g = np.where(ok, g, 0)
    Image.fromarray((g * 255).astype(np.uint8), mode="L").save(path)


# ---------- широкі смуги підвищеного «шумового дна» (основний метод) ----------
# Спостереження на реальних знімках: завади виглядають як широкі м'які яскраві смуги вздовж дальності
# (кілька км по азимуту), а не тонкі лінії. Вони ДОДАЮТЬ потужність незалежно від сцени, тому їх видно
# на темних ділянках (море, тіні). Метод: для рядків (згрупованих по 8) у кожному блоці дальності
# беремо 10-й перцентиль інтенсивності («шумове дно») і порівнюємо з ковзним низьким перцентилем
# уздовж азимуту. Перевищення в дБ = «excess».

import warnings


@dataclass
class BandMap:
    excess: np.ndarray   # (rows//group, nblocks) дБ над базовою лінією (NaN = немає даних)
    edges: np.ndarray    # межі блоків по колонках
    group: int


def detect_bands(arr: np.ndarray, nblocks: int = 24, group: int = 8, base_win: int = 201,
                 base_pct: float = 20.0, chunk: int = 1024) -> BandMap:
    rows, cols = arr.shape
    edges = np.linspace(0, cols, nblocks + 1).astype(np.int64)
    g_total = rows // group
    floor_db = np.full((g_total, nblocks), np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for r in range(0, g_total * group, chunk):
            c = np.asarray(arr[r : r + chunk], dtype=np.float32)
            n = (c.shape[0] // group) * group
            if n == 0:
                break
            c = c[:n]
            g = n // group
            inten = (c * c).reshape(g, group, cols).sum(axis=1, dtype=np.float64)
            cnt = (c > 0).reshape(g, group, cols).sum(axis=1)
            mean_g = np.where(cnt >= group * 0.75, inten / np.maximum(cnt, 1), np.nan)
            r0 = r // group
            for b in range(nblocks):
                blk = mean_g[:, edges[b] : edges[b + 1]]
                ok = np.isfinite(blk).mean(axis=1) > 0.6
                p10 = np.nanpercentile(blk, 10, axis=1)
                floor_db[r0 : r0 + g, b] = np.where(ok, 10.0 * np.log10(p10), np.nan)
        excess = np.full_like(floor_db, np.nan)
        pad = base_win // 2
        for b in range(nblocks):
            x = floor_db[:, b]
            if np.isfinite(x).sum() < base_win:
                continue
            v = np.lib.stride_tricks.sliding_window_view(np.pad(x, pad, mode="edge"), base_win)
            excess[:, b] = x - np.nanpercentile(v, base_pct, axis=-1)
    return BandMap(excess, edges, group)


def band_scene_metrics(bm: BandMap) -> dict:
    e = bm.excess[np.isfinite(bm.excess)]
    if e.size == 0:
        return {"cells_valid": 0, "mean_excess": None, "max_excess": None, "frac3": None, "frac6": None}
    p = np.clip(e, 0, None)
    return {
        "cells_valid": int(e.size),
        "mean_excess": float(p.mean()),
        "max_excess": float(e.max()),
        "frac3": float((e > 3).mean()),
        "frac6": float((e > 6).mean()),
    }


def _band_window_slice(bm: BandMap, w: "Window") -> np.ndarray:
    r0 = int(w.row_idx.min()) // bm.group
    r1 = min(int(w.row_idx.max()) // bm.group + 1, bm.excess.shape[0])
    c0, c1 = int(w.col_idx.min()), int(w.col_idx.max()) + 1
    b0 = int(np.searchsorted(bm.edges, c0, side="right") - 1)
    b1 = int(np.searchsorted(bm.edges, c1, side="left"))
    b0, b1 = max(b0, 0), min(max(b1, b0 + 1), bm.excess.shape[1])
    return bm.excess[r0:r1, b0:b1]


def band_window_metrics(bm: BandMap, w: "Window") -> dict:
    e = _band_window_slice(bm, w)
    e = e[np.isfinite(e)]
    if e.size == 0:
        return {"cells_valid": 0, "mean_excess": None, "max_excess": None, "frac3": None, "frac6": None}
    return {
        "cells_valid": int(e.size),
        "mean_excess": float(np.clip(e, 0, None).mean()),
        "max_excess": float(e.max()),
        "frac3": float((e > 3).mean()),
        "frac6": float((e > 6).mean()),
    }


def band_overlay_png(bm: BandMap, w: "Window", path: Path) -> None:
    """Червоний шар: прозорість росте разом із перевищенням (1.5 дБ і менше: прозоро; ≥9.5 дБ: майже суцільно)."""
    r = np.clip(w.row_idx // bm.group, 0, bm.excess.shape[0] - 1)
    blk = np.clip(np.searchsorted(bm.edges, w.col_idx, side="right") - 1, 0, bm.excess.shape[1] - 1)
    val = bm.excess[r, blk]
    ok = np.isfinite(val) & np.isfinite(w.db)
    alpha = np.where(ok, np.clip((val - 1.5) / 8.0, 0, 1) * 200, 0).astype(np.uint8)
    rgba = np.zeros(val.shape + (4,), dtype=np.uint8)
    rgba[..., 0] = 255
    rgba[..., 1] = 30
    rgba[..., 2] = 30
    rgba[..., 3] = alpha
    Image.fromarray(rgba, mode="RGBA").save(path)


# ---------- (старий) детектор тонких смуг RFI ----------

@dataclass
class RfiMap:
    z: np.ndarray        # (rows, nblocks) робастний z-бал (NaN = немає даних)
    flag: np.ndarray     # (rows, nblocks) bool
    edges: np.ndarray    # межі блоків по колонках


def block_row_means(arr: np.ndarray, nblocks: int = 24, chunk: int = 1024) -> tuple[np.ndarray, np.ndarray]:
    rows, cols = arr.shape
    edges = np.linspace(0, cols, nblocks + 1).astype(np.int64)
    out = np.full((rows, nblocks), np.nan, dtype=np.float64)
    for r in range(0, rows, chunk):
        c = np.asarray(arr[r : r + chunk], dtype=np.float32)
        valid = c > 0
        sq = c * c
        for b in range(nblocks):
            s0, s1 = edges[b], edges[b + 1]
            v = valid[:, s0:s1]
            n = v.sum(axis=1)
            tot = (sq[:, s0:s1] * v).sum(axis=1, dtype=np.float64)
            ok = n > 0.6 * (s1 - s0)
            out[r : r + chunk, b] = np.where(ok, tot / np.maximum(n, 1), np.nan)
    return out, edges


def _rolling_median(x: np.ndarray, win: int) -> np.ndarray:
    pad = win // 2
    p = np.pad(x, pad, mode="edge")
    v = np.lib.stride_tricks.sliding_window_view(p, win)
    with np.errstate(all="ignore"):
        return np.nanmedian(v, axis=-1)


def detect_rfi(arr: np.ndarray, nblocks: int = 24, win: int = 101,
               z_thr: float = 6.0, min_excess_db: float = 1.0) -> RfiMap:
    means, edges = block_row_means(arr, nblocks)
    with np.errstate(all="ignore"):
        m_db = 10.0 * np.log10(means)
    z = np.full_like(m_db, np.nan)
    flag = np.zeros(m_db.shape, dtype=bool)
    for b in range(nblocks):
        col = m_db[:, b]
        if np.isfinite(col).sum() < win * 2:
            continue
        resid = col - _rolling_median(col, win)
        med = np.nanmedian(resid)
        sigma = 1.4826 * np.nanmedian(np.abs(resid - med))
        if not np.isfinite(sigma) or sigma <= 0:
            continue
        zb = (resid - med) / sigma
        z[:, b] = zb
        flag[:, b] = np.isfinite(zb) & (zb > z_thr) & (resid > min_excess_db)
    return RfiMap(z, flag, edges)


def scene_metrics(rm: RfiMap) -> dict:
    valid = np.isfinite(rm.z)
    n_valid = int(valid.sum())
    return {
        "cells_valid": n_valid,
        "cells_flagged": int(rm.flag.sum()),
        "flag_fraction": float(rm.flag.sum() / n_valid) if n_valid else None,
        "rows_flagged": int(rm.flag.any(axis=1).sum()),
        "max_z": float(np.nanmax(rm.z)) if n_valid else None,
    }


def window_metrics(rm: RfiMap, w: Window) -> dict:
    r0, r1 = int(w.row_idx.min()), int(w.row_idx.max()) + 1
    c0, c1 = int(w.col_idx.min()), int(w.col_idx.max()) + 1
    b0 = int(np.searchsorted(rm.edges, c0, side="right") - 1)
    b1 = int(np.searchsorted(rm.edges, c1, side="left"))
    b0, b1 = max(b0, 0), min(max(b1, b0 + 1), rm.flag.shape[1])
    z = rm.z[r0:r1, b0:b1]
    f = rm.flag[r0:r1, b0:b1]
    nv = int(np.isfinite(z).sum())
    return {
        "win_cells_valid": nv,
        "win_cells_flagged": int(f.sum()),
        "win_flag_fraction": float(f.sum() / nv) if nv else None,
        "win_rows_flagged": int(f.any(axis=1).sum()),
        "win_max_z": float(np.nanmax(z)) if nv else None,
    }


def overlay_png(rm: RfiMap, w: Window, path: Path, dilate_rows: int = 3) -> None:
    """Прозорий червоний шар: пікселі, чий рядок/блок позначений як RFI (рядки потовщені)."""
    flag = rm.flag.copy()
    for s in range(1, dilate_rows + 1):
        flag[s:] |= rm.flag[:-s]
        flag[:-s] |= rm.flag[s:]
    blk = np.clip(np.searchsorted(rm.edges, w.col_idx, side="right") - 1, 0, flag.shape[1] - 1)
    hit = flag[w.row_idx, blk] & np.isfinite(w.db)
    rgba = np.zeros(hit.shape + (4,), dtype=np.uint8)
    rgba[hit] = (255, 40, 40, 200)
    Image.fromarray(rgba, mode="RGBA").save(path)
