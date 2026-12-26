"""Звичне відлуння місця в сирому записі (RAW).

Суша відбиває сильніше за море, тому рівень приймача над берегом піднімається на 5-10 дБ і без жодної завади (перевірено на заході
Ірландії). Щоб не рахувати це завадою, від рівня віднімаємо медіану того самого місця на інших прольотах тією ж трасою.
Рядки, де чути сигнал із малюнком (розгортка, стала частота, імпульс), в еталон не беремо.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

CYCLE, STEP, NBIN = 12 * 86400, 0.2, 260   # с: цикл повторення траси; крок і довжина профілю
MIN_REF, NOISE_DB = 3, 8.0                  # дБ: поріг підібрано за Ірландією (хибного шуму 0,1% часу)
SHAPED = {"sweep", "cw", "pulse"}


def profile(rows: list[dict]) -> dict:
    """Медіанний рівень рядків без малюнка: (3 смуги, NBIN кроків по 0,2 с від початку запису)."""
    t = np.array([r["t"] for r in rows]); iw = np.array([int(r["iw"][2]) - 1 for r in rows])
    e = np.nan_to_num(np.array([r["E"] for r in rows], float)); plain = np.array([not SHAPED & set(r["kinds"]) for r in rows])
    t0 = float(t.min()); b = np.clip(((t - t0) / STEP).astype(int), 0, NBIN - 1); p = np.full((3, NBIN), np.nan)
    for i in range(3):
        m = plain & (iw == i)
        for k in np.unique(b[m]):
            p[i, k] = np.median(e[m & (b == k)])
    return {"t0": t0, "p": p}


def load(folder: Path) -> dict[str, dict]:
    return {f.stem: profile(json.loads(f.read_text(encoding="utf-8"))["rows"]) for f in sorted(folder.glob("2*.json")) if f.stem.isdigit()}


def _shift(p: np.ndarray, k: int) -> np.ndarray:
    q = np.full_like(p, np.nan)
    if k >= 0:
        q[:, k:] = p[:, : NBIN - k]
    else:
        q[:, :k] = p[:, -k:]
    return q


def baseline(key: str, scenes: dict[str, dict]) -> np.ndarray | None:
    """Звичний рівень місць цього запису (3, NBIN), дБ >= 0. None, якщо порівняти нема з чим."""
    s, ref = scenes[key], []
    for k, o in scenes.items():
        if k == key:
            continue
        d = (o["t0"] - s["t0"] + CYCLE / 2) % CYCLE - CYCLE / 2
        if abs(d) < 25:   # той самий супутник, та сама траса: зсув відомий з часу
            ref.append(_shift(o["p"], int(round(d / STEP)))); continue
        if abs((o["t0"] - s["t0"] + 43200) % 86400 - 43200) > 150:
            continue
        best = (0.75, None)   # інший супутник на тій самій трасі: зсув шукаємо за формою профілю
        for n in range(-60, 61):
            q = _shift(o["p"], n); m = np.isfinite(q) & np.isfinite(s["p"])
            if m.sum() < 120:
                continue
            a, b = np.clip(q[m], -1, 12), np.clip(s["p"][m], -1, 12)
            if a.std() == 0 or b.std() == 0:
                continue
            r = np.corrcoef(a, b)[0, 1]
            if r > best[0]:
                best = (r, q)
        if best[1] is not None:
            ref.append(best[1])
    if len(ref) < MIN_REF:
        return None
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.maximum(np.nan_to_num(np.nanmedian(np.array(ref), axis=0)), 0)


def at(base: np.ndarray | None, t0: float, t: np.ndarray, iw: int) -> np.ndarray:
    """Звичний рівень (дБ) у моменти t смуги iw (0-2)."""
    t = np.asarray(t, float)
    return np.zeros(len(t)) if base is None else base[iw, np.clip(((t - t0) / STEP).astype(int), 0, NBIN - 1)]


def clean_noise(rows: list[dict], base: np.ndarray | None, t0: float) -> None:
    """Лишає клас noise тільки там, де рівень щонайменше на 8 дБ вищий за звичний для місця. Без еталона шум не підтверджуємо."""
    for r in rows:
        if "noise" in r["kinds"] and (base is None or r["E"] - at(base, t0, [r["t"]], int(r["iw"][2]) - 1)[0] < NOISE_DB):
            r["kinds"].remove("noise")
