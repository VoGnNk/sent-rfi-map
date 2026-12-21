"""Шар «RAW + знімок»: підйом завади по рядках із ехо-пакетів RAW переноситься на рядки знімка GRD (за часом і підсмугою).

Для пікселя вікна: рядок GRD -> час (лінійно між початком і кінцем сцени з імені файла) -> E_raw(час) у підсмузі, до якої належить стовпець.
Перевірка за SLC-істиною (карта S у data/analysis/slc/proj_<дата>.npz) на чотирьох датах: кореляція, повнота й точність при S>3 дБ.
    .venv\\Scripts\\python.exe -I analysis\\raw_layer.py
"""
from __future__ import annotations
import datetime as dt, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATES = ["20251108", "20251231", "20261108", "20261116"]
SW_EDGES = (0.335, 0.67)      # частки ширини GRD: межі IW1|IW2|IW3 (наближення)


def scene_times(name: str):
    p = name.split("_")
    f = "%Y%m%dT%H%M%S"
    a = dt.datetime.strptime(p[4], f).replace(tzinfo=dt.timezone.utc).timestamp()
    b = dt.datetime.strptime(p[5], f).replace(tzinfo=dt.timezone.utc).timestamp()
    return a, b


def grd_annot(name: str):
    """(функція рядок->час, межі підсмуг у відліках [кінець IW1, кінець IW2], кількість відліків) за анотацією GRD; None, якщо файла нема."""
    import glob, re
    fs = glob.glob(str(ROOT / "data/raw" / name / "annot-*.xml"))
    if not fs:
        return None
    t = open(fs[0], encoding="utf-8").read()
    t0 = re.search(r"<productFirstLineUtcTime>([^<]+)<", t).group(1)
    dt_l = float(re.search(r"<azimuthTimeInterval>([^<]+)<", t).group(1))
    ns = int(re.search(r"<numberOfSamples>(\d+)<", t).group(1))
    t0 = dt.datetime.fromisoformat(t0).replace(tzinfo=dt.timezone.utc).timestamp()
    ends = {m[0]: int(m[1]) for m in re.findall(r"<swath>(IW\d)</swath>.*?<lastRangeSample>(\d+)</lastRangeSample>", t, flags=re.S)}
    return (lambda r: t0 + np.asarray(r, np.float64) * dt_l), (ends.get("IW1", int(0.335 * ns)), ends.get("IW2", int(0.67 * ns))), ns


def row_times(name: str, nrows: int):
    a = grd_annot(name)
    if a:
        return a[0], 0.0
    s0, s1 = scene_times(name)
    return (lambda r: s0 + (np.asarray(r, np.float64) / max(nrows - 1, 1)) * (s1 - s0)), None


def raw_pixel_map(row, col, shape, rt, echo, lag=0.0, edges=None, name=None):
    h, w = shape
    t0_ = rt(row)
    if edges is None:
        edges = (SW_EDGES[0] * w, SW_EDGES[1] * w)
    sw = np.where(col <= edges[0], 0, np.where(col <= edges[1], 1, 2))
    out = np.full(row.shape, np.nan, np.float32)
    for k, iw in enumerate(("iw1", "iw2", "iw3")):
        m = (sw == k) & (row >= 0) & (col >= 0)
        if not m.any() or f"{iw}_t" not in echo.files:
            continue
        et = echo[f"{iw}_t"]; ee = echo[f"{iw}_E"].astype(np.float64)
        ok = np.isfinite(ee)
        lg = lag[k] if hasattr(lag, "__len__") else lag
        out[m] = np.interp(t0_[m] + lg, et[ok], ee[ok], left=np.nan, right=np.nan)
    return out


def metrics(pred, truth, thr_t=3.0, thr_p=3.0):
    m = np.isfinite(pred) & np.isfinite(truth)
    p, s = pred[m] > thr_p, truth[m] > thr_t
    tp = (p & s).sum()
    return dict(corr=float(np.corrcoef(np.clip(pred[m], -5, 40), np.clip(truth[m], -5, 40))[0, 1]) if m.sum() > 10 and np.std(pred[m]) > 0 else float("nan"),
                recall=float(tp / max(s.sum(), 1)), prec=float(tp / max(p.sum(), 1)), truth_frac=float(s.mean()), n=int(m.sum()))


def main():
    for date in DATES:
        pj = np.load(ROOT / "data/analysis/slc" / f"proj_{date}.npz")
        name = str(pj["name"])
        w = np.load(ROOT / "data/windows/kerch_bridge" / f"{name}.npz")
        echo = np.load(ROOT / "data/analysis/raw/echo" / f"{date}.npz") if (ROOT / "data/analysis/raw/echo" / f"{date}.npz").exists() else np.load(ROOT / "data/analysis/raw" / f"echo_{date}.npz")
        S, cand = pj["S"], pj["cand"]
        row, col, shape = w["row"], w["col"], tuple(int(v) for v in w["shape"])
        print(f"\n== {date}  {name[:3]}  GRD {shape}, вікно: стовпці {col[col>0].min()}..{col.max()} ({100*col[col>0].min()/shape[1]:.0f}-{100*col.max()/shape[1]:.0f}% ширини), рядки {row[row>0].min()}..{row.max()}")
        best = None
        ga = grd_annot(name); rt, resid = row_times(name, shape[0])
        print(f"   час рядка за вектором шуму, нев'язка {resid if resid is None else round(resid,3)} с")
        for lag in np.arange(-3.0, 3.01, 0.25):
            r = raw_pixel_map(row, col, shape, rt, echo, lag, ga[1] if ga else None)
            m = metrics(r, S)
            if best is None or (m["corr"] == m["corr"] and m["corr"] > best[1]["corr"]):
                best = (lag, m)
        lag, m = best
        print(f"   найкращий зсув часу {lag:+.2f} с: кореляція RAW-шару з SLC-істиною {m['corr']:+.2f}")
        r = raw_pixel_map(row, col, shape, rt, echo, lag, ga[1] if ga else None)
        base = metrics(cand, S, 3.0, 6.5)
        print(f"   істина S>3 дБ: {100*m['truth_frac']:.0f}% вікна | GRD-кандидат (поріг 6,5): corr {base['corr']:+.2f}, повнота {100*base['recall']:.0f}%, точність {100*base['prec']:.0f}%")
        for thr in (3.0, 4.5, 6.0):
            comb = np.where(r >= thr, cand, 0.0).astype(np.float32); comb[~np.isfinite(cand)] = np.nan
            mm = metrics(comb, S, 3.0, 6.5)
            print(f"   RAW>={thr} AND GRD: corr {mm['corr']:+.2f}, повнота {100*mm['recall']:.0f}%, точність {100*mm['prec']:.0f}%")
        mm = metrics(r, S, 3.0, 4.5)
        print(f"   лише RAW (E>4,5): повнота {100*mm['recall']:.0f}%, точність {100*mm['prec']:.0f}%")


if __name__ == "__main__":
    main()
