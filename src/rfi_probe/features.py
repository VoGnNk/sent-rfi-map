"""Компактні ознаки з великих файлів: SLC (підлога шуму по рядках і піддіапазонах, темний спектр по бурстах, геоприв'язка)
і RAW Level-0 (шумові пакети: потужність, спектр, вузькосмугові піки). Після видобутку великі файли можна видаляти.

Підлога L(y): 10-й перцентиль потужності блоків по 256 відліків уздовж рядка (найтемніші місця). Еталон B(p): 20-й перцентиль L
по бурстах для позиції p у бурсті. Перевищення E = L - B. Для піддіапазонів те саме по 8 смугах спектра (сегменти по 1024).
Ec = max(E, max_k E_k).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np

from .slc import SlcTiff, load_annotation, load_geogrid

BLK, SEGN, NB = 256, 1024, 8
CHUNK = 200
GPS0 = dt.datetime(1980, 1, 6)
LEAP = 18  # GPS-UTC, секунд (діє з 2017 року)


def valid_cols(info) -> tuple[int, int]:
    f = np.concatenate([b["first"][b["first"] >= 0] for b in info.bursts])
    l = np.concatenate([b["last"][b["last"] >= 0] for b in info.bursts])
    return int(f.max()) + 40, int(l.min()) - 40


def _smooth_az(E: np.ndarray, k: int = 9) -> np.ndarray:
    out = E.copy()
    h = k // 2
    for i in range(h, len(E) - h):
        w = E[i - h : i + h + 1]
        if np.isfinite(w).sum() >= h + 1:
            out[i] = np.nanmedian(w)
    return out


def _burst_baseline_excess(L: np.ndarray, lpb: int) -> tuple[np.ndarray, np.ndarray]:
    n = len(L)
    nbur = int(np.ceil(n / lpb))
    pad = np.full(nbur * lpb, np.nan, np.float32)
    pad[:n] = L
    M = pad.reshape(nbur, lpb)
    with np.errstate(all="ignore"):
        B = np.nanpercentile(M, 20, axis=0)
    E = (M - B[None, :]).reshape(-1)[:n]
    return _smooth_az(E), np.tile(B, nbur)[:n]


def slc_swath_features(tiff: Path, annotation: Path) -> dict:
    """Один прохід по tiff підсмуги. Повертає словник масивів для np.savez."""
    info = load_annotation(annotation)
    geo = load_geogrid(annotation)
    t = SlcTiff(tiff)
    c0, c1 = valid_cols(info)
    n, lpb = t.n_lines, info.lines_per_burst
    nblk = (c1 - c0) // BLK
    nseg = (c1 - c0) // SEGN
    f = np.fft.fftfreq(SEGN, 1 / info.fs) / 1e6
    half = info.proc_bw_range / 2e6 * 0.9
    edges = np.linspace(-half, half, NB + 1)
    masks = [(f >= edges[k]) & (f < edges[k + 1]) for k in range(NB)]
    win = np.hanning(SEGN).astype(np.float32)
    nbur = int(np.ceil(n / lpb))
    L = np.full(n, np.nan, np.float32)
    Lsub = np.full((n, NB), np.nan, np.float32)
    dark = np.zeros((nbur, SEGN), np.float64)
    dcnt = np.zeros(nbur, np.int64)
    try:
        for y in range(0, n, CHUNK):
            x = t.read_lines(y, min(y + CHUNK, n))
            ok = (x[:, c0 : c0 + nseg * SEGN] != 0).mean(1) > 0.9
            xb = x[:, c0 : c0 + nblk * BLK]
            p = (np.abs(xb) ** 2).reshape(x.shape[0], nblk, BLK).mean(-1)
            L[y : y + x.shape[0]] = np.where(ok, np.percentile(10 * np.log10(p + 1e-9), 10, axis=1), np.nan)
            seg = x[:, c0 : c0 + nseg * SEGN].reshape(x.shape[0], nseg, SEGN)
            P = np.abs(np.fft.fft(seg * win, axis=-1)) ** 2
            bands = np.stack([P[..., m].mean(-1) for m in masks], -1)
            Lsub[y : y + x.shape[0]] = np.where(ok[:, None], np.percentile(10 * np.log10(bands + 1e-9), 10, axis=1), np.nan)
            sp = P.mean(-1)                                    # потужність сегментів
            thr = np.percentile(sp, 30, axis=1, keepdims=True)
            sel = (sp <= thr) & ok[:, None]
            for i in range(x.shape[0]):
                if sel[i].any():
                    b = (y + i) // lpb
                    dark[b] += P[i][sel[i]].sum(0)
                    dcnt[b] += int(sel[i].sum())
    finally:
        t.close()
    E, B = _burst_baseline_excess(L, lpb)
    Es = np.full((n, NB), np.nan, np.float32)
    for k in range(NB):
        Es[:, k] = _burst_baseline_excess(Lsub[:, k], lpb)[0]
    with np.errstate(all="ignore"):
        Emax = np.nanmax(Es, axis=1)
    dark_db = np.where(dcnt[:, None] > 0, 10 * np.log10(dark / np.maximum(dcnt[:, None], 1) + 1e-9), np.nan)
    return {
        "L": L, "E": E, "B": B, "Esub": Es, "Emax": Emax, "Ec": np.fmax(E, Emax), "c0": c0, "c1": c1, "lpb": lpb,
        "f": np.fft.fftshift(f), "dark_db": np.fft.fftshift(dark_db, axes=1).astype(np.float16),
        "burst_times": np.array([b["time"] for b in info.bursts]), "az_dt": info.az_dt, "fs": info.fs, "bw": info.proc_bw_range,
        "geo_line": geo["line"], "geo_pixel": geo["pixel"], "geo_lat": geo["lat"], "geo_lon": geo["lon"],
    }


# ---------- RAW: шумові пакети ----------

def _utc(coarse, fine) -> dt.datetime:
    return GPS0 + dt.timedelta(seconds=float(coarse) + float(fine) - LEAP)


def _peaks(S: np.ndarray, f: np.ndarray, k: int = 3) -> list[tuple[float, float]]:
    db = 10 * np.log10(S + 1e-9)
    d = db - np.convolve(db, np.ones(401) / 401, mode="same")
    out: list[tuple[float, float]] = []
    for i in np.argsort(-d):
        if abs(f[i]) < 20 and d[i] > 6 and all(abs(f[i] - o[0]) > 0.5 for o in out):
            out.append((round(float(f[i]), 3), round(float(d[i]), 1)))
        if len(out) >= k:
            break
    return out


def raw_noise_features(dat: Path) -> tuple[list[dict], np.ndarray]:
    """Шумові вимірювання RAW-файла: список словників і масив спектрів (n x 1024 бінів, дБ). Потрібен пакет sentinel1decoder."""
    import sentinel1decoder as s1

    nf = 8192
    L0 = s1.Level0File(str(dat))
    md = L0.packet_metadata
    sm = L0.get_chunks_summary()
    f = np.fft.fftshift(np.fft.fftfreq(nf, 1 / 64.345e6)) / 1e6
    rows, specs = [], []
    for sw, iw in ((10, "IW1"), (11, "IW2"), (12, "IW3")):
        for ch in sm.get(f"noise_swath_{sw}", []):
            x = L0.get_acquisition_chunk_data(ch)
            n = x.shape[1] // nf
            seg = x[:, : n * nf].reshape(-1, nf)
            S = np.fft.fftshift((np.abs(np.fft.fft(seg * np.hanning(nf), axis=1)) ** 2).mean(0))
            r = md.xs(ch, level=0)
            t = _utc(r["Coarse Time"].iloc[0], r["Fine Time"].iloc[0])
            rows.append({"iw": iw, "utc": t.isoformat(), "P_dB": round(float(10 * np.log10((np.abs(x) ** 2).mean())), 2),
                         "peaks": _peaks(S, f)})
            specs.append(10 * np.log10(S.reshape(1024, -1).mean(1) + 1e-9))
    for iw in ("IW1", "IW2", "IW3"):
        ps = sorted(r["P_dB"] for r in rows if r["iw"] == iw)
        base = float(np.median(ps[:3])) if len(ps) >= 3 else float("nan")
        for r in rows:
            if r["iw"] == iw:
                r["excess_dB"] = round(r["P_dB"] - base, 1)
    return rows, (np.array(specs, np.float16) if specs else np.zeros((0, 1024), np.float16))
