"""Детектор завад «RAW + знімок».

Старий детектор бачив лише яскравість знімка, тому плутав заваду з хвилями й полями. Тут спершу питаємо сирий запис (RAW):
чи було чути сторонній сигнал саме тоді, коли знімались ці рядки. Лише потім дивимось, де на знімку це посвітлішало.

1) RAW -> рядки знімка. У режимі TOPS блок записується ~0,8-1,1 с, а на знімку займає ~3,1 с: промінь хитається вздовж польоту.
   Тому час розтягуємо відносно центру блоку в K разів (K підібрано за SLC на 65 датах: кореляція 0,83-0,90 проти 0,71-0,75 без розтягу).
   Суша й море самі різняться гучністю в RAW, тому від рівня віднімаємо звичайний для цього місця (surface_free).
2) Звичайний вигляд місця: медіана по тих знімках того ж треку, де RAW у цих рядках ЧИСТИЙ (раніше еталон псували самі завади).
3) Посвітління знімка рахуємо по темних пікселях шматками (вздовж рядка ~2,5 км, упоперек ~0,3 км) і множимо на дозвіл RAW.
4) Чорні провали: RAW чує сильну заваду, а рядки знімка ТЕМНІШІ за звичайні. Імовірно, обробка ESA відняла заваду разом із корисним
   сигналом. Їх віддаємо окремим від'ємним рівнем.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import numpy as np

STRETCH = {"iw1": 4.4, "iw2": 3.2, "iw3": 4.0}
BURST_HALF = 1.56          # с: половина блоку на знімку
RAW_CLEAN, RAW_LO, RAW_HI = 1.5, 1.5, 4.0   # дБ: чисто / дозвіл починається / повний дозвіл
MIN_REF = 5
RED_LO, RED_HI = 2.0, 8.0  # дБ посвітління: прозоро / майже суцільно


def grd_geometry(annot: Path):
    t = annot.read_text(encoding="utf-8")
    t0 = dt.datetime.fromisoformat(re.search(r"<productFirstLineUtcTime>([^<]+)<", t).group(1)).replace(tzinfo=dt.timezone.utc).timestamp()
    step = float(re.search(r"<azimuthTimeInterval>([^<]+)<", t).group(1))
    ends = {a: int(b) for a, b in re.findall(r"<swath>(IW\d)</swath>.*?<lastRangeSample>(\d+)</lastRangeSample>", t, flags=re.S)}
    return t0, step, ends["IW1"], ends["IW2"]


def _bursts(t: np.ndarray) -> list[np.ndarray]:
    return [b for b in np.split(np.arange(len(t)), np.where(np.diff(t) > 0.3)[0] + 1) if len(b) > 300]


def raw_on_time(tz: np.ndarray, t: np.ndarray, e: np.ndarray, iw: str) -> np.ndarray:
    """Рівень завади RAW (дБ) для моментів tz осі знімка (zero-Doppler). NaN там, де супутник цього блоку не записував."""
    out = np.full(tz.shape, np.nan)
    for b in _bursts(t):
        c = t[b].mean()
        m = np.abs(tz - c) < BURST_HALF
        # сусідні блоки перекриваються на ~0,3 с, і невідомо, з якого взято рядок: беремо сильніший
        out[m] = np.fmax(out[m], np.interp((tz[m] - c) / STRETCH[iw], t[b] - c, e[b]))
    return out


def subswath(col: np.ndarray, geom) -> np.ndarray:
    return np.where(col <= geom[2], 0, np.where(col <= geom[3], 1, 2))


def raw_map(row: np.ndarray, col: np.ndarray, geom, echo) -> np.ndarray:
    t0, step = geom[:2]
    out = np.full(row.shape, np.nan, np.float32)
    sw = subswath(col, geom)
    for k, iw in enumerate(("iw1", "iw2", "iw3")):
        m = (sw == k) & (row > 0) & (col > 0)
        if m.any() and f"{iw}_t" in echo:
            e = np.asarray(echo[f"{iw}_E"], np.float64); ok = np.isfinite(e)
            out[m] = raw_on_time(t0 + row[m] * step, np.asarray(echo[f"{iw}_t"])[ok], e[ok], iw)
    return out


def surface_free(raws: np.ndarray) -> np.ndarray:
    """Стек RAW-рівнів одного треку без внеску самої поверхні: мінус 25-й перцентиль по датах."""
    with np.errstate(all="ignore"):
        return raws - np.nan_to_num(np.nanpercentile(raws, 25, axis=0))


def reference(dbs: np.ndarray, raws: np.ndarray) -> np.ndarray:
    """Звичайний рівень пікселя (дБ) за чистими спостереженнями; де їх мало, 20-й перцентиль усіх."""
    clean = np.where(raws < RAW_CLEAN, dbs, np.nan)
    n = np.isfinite(clean).sum(0)
    with np.errstate(all="ignore"):
        a, b = np.nanmedian(clean, 0), np.nanpercentile(dbs, 20, axis=0)
    return np.where(n >= MIN_REF, a, np.where(np.isfinite(dbs).sum(0) >= MIN_REF, b, np.nan))


def _wsmooth(v: np.ndarray, w: np.ndarray, sy: float, sx: float) -> np.ndarray:
    def g(a, s, ax):
        r = int(3 * s); k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2); k /= k.sum()
        n = a.shape[ax]; f = np.fft.rfft(a, n + 2 * r, axis=ax); kf = np.fft.rfft(k, n + 2 * r)
        shp = [1, 1]; shp[ax] = -1
        return np.take(np.fft.irfft(f * kf.reshape(shp), n + 2 * r, axis=ax), np.arange(r, r + n), axis=ax)
    num, den = g(g(v * w, sy, 0), sx, 1), g(g(w, sy, 0), sx, 1)
    return np.where(den > 0.02, num / np.maximum(den, 1e-6), np.nan)


def _shear(a: np.ndarray, slope: float, back: bool = False) -> np.ndarray:
    """Зсув стовпців, щоб рядки супутника стали горизонтальними (знімок повернутий на північ)."""
    h, w = a.shape; sh = np.round((np.arange(w) - w / 2) * slope).astype(int) * (-1 if back else 1)
    out = np.full_like(a, np.nan)
    for x in range(w):
        s = sh[x]
        if s >= 0: out[: h - s, x] = a[s:, x]
        else: out[-s:, x] = a[: h + s, x]
    return out


def _row_median(e: np.ndarray, ok: np.ndarray, row: np.ndarray, sw: np.ndarray, step: int = 24) -> np.ndarray:
    """Медіана відхилення по всьому рядку підсмуги: провал затемнює і воду, і сушу разом, а штиль лише воду."""
    out = np.zeros(e.shape, np.float32)
    for k in range(3):
        m = ok & (sw == k)
        if m.sum() < 2000:
            continue
        g = row[m] // step; g0 = g.min(); n = int(g.max() - g0 + 1); o = np.argsort(g, kind="stable"); v = e[m][o]
        cut = np.searchsorted(g[o] - g0, np.arange(n + 1))
        med = np.array([np.median(v[a:b]) if b - a > 60 else 0.0 for a, b in zip(cut[:-1], cut[1:])])
        out[m] = med[g - g0]
    return out


def detect(db: np.ndarray, ref: np.ndarray, raw: np.ndarray, row: np.ndarray, sw: np.ndarray) -> np.ndarray:
    """Рівень завади на знімку, дБ: >0 посвітління, <0 чорний провал, 0 завади нема, NaN поза знімком."""
    ok = np.isfinite(db) & np.isfinite(ref)
    if ok.sum() < 1000:
        return np.full(db.shape, np.nan, np.float32)
    e = np.where(ok, np.clip(db - ref, -6, 30), 0.0)
    # погода й сезон міняють увесь знімок: знімаємо рівень чистих за RAW рядків, окремо для темної й світлої поверхні
    dark = ref < np.nanmedian(ref[ok])
    for m in (dark, ~dark):
        c = ok & m & (raw < RAW_CLEAN)
        if c.sum() > 3000:
            e[ok & m] -= np.clip(np.median(e[c]), -4, 4)
    # темна поверхня показує заваду краще за світлу
    w = np.where(ok, 10 ** (-(ref - np.nanpercentile(ref[ok], 5)) / 10), 0.0)
    good = (row > 0)
    gy, gx = np.gradient(row.astype(np.float64)); g = good & (np.abs(gy) > 1e-6) & (np.abs(gx) < 60) & (np.abs(gy) < 60)
    slope = float(np.clip(-np.median(gx[g]) / np.median(gy[g]), -1, 1)) if g.any() else 0.0
    pad = int(abs(slope) * db.shape[1] / 2) + 2                         # запас, щоб зсув не з'їв краї знімка
    ep, wp = (np.pad(a, ((pad, pad), (0, 0))) for a in (e, w))
    es, ws = np.nan_to_num(_shear(ep, slope)), np.nan_to_num(_shear(wp, slope))
    lvl = _shear(_wsmooth(es, ws, 2.0, 25.0), slope, back=True)[pad:-pad]
    gate = np.clip((raw - RAW_LO) / (RAW_HI - RAW_LO), 0, 1)
    lvl = np.nan_to_num(lvl) * np.nan_to_num(gate)
    # провал визнаємо лише там, де RAW чув сильну заваду і потемнів увесь рядок
    med, rw = _row_median(e, ok, row, sw), np.nan_to_num(raw)
    hole = ((rw > RAW_HI) & (med < -3.0)) | ((rw > 7.5) & (med < -1.5))
    lvl = np.where((lvl < 0) & ~hole, 0.0, lvl)
    return np.where(ok & np.isfinite(raw), lvl, np.nan).astype(np.float32)


def overlay_rgba(level: np.ndarray) -> np.ndarray:
    """Червоне: знімок посвітлішав від завади. Блакитне: чорний провал на місці завади."""
    v = np.nan_to_num(level)
    a = np.clip((np.abs(v) - RED_LO) / (RED_HI - RED_LO), 0, 1)
    out = np.zeros(level.shape + (4,), np.uint8); out[..., :3] = np.where((v < 0)[..., None], (40, 150, 255), (255, 40, 40))
    out[..., 3] = np.where(a > 0, 60 + a * 130, 0).astype(np.uint8)
    return out
