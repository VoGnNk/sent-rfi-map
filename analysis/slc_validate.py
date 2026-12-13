"""Незалежна перевірка детектора по стеку (GRD) за SLC: карта перевищення «підлоги» SLC проєктується на те саме вікно 40x40 км.

SLC-карта: для кожного пікселя вікна (lat,lon) -> (рядок, відлік) через сітку геоприв'язки підсмуги -> E(рядок) з slc_full.py.
Порівняння з GRD: перший прохід (кандидати), другий прохід (червоне). Вихід: montage + метрики.
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_validate.py"""
from __future__ import annotations
import glob, json, sys
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import stack  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402
from rfi_probe.slc import fit_inverse_geo, load_geogrid  # noqa: E402

OUT = ROOT / "data" / "analysis" / "slc"
loc = next(l for l in load_locations() if l.id == "kerch_bridge")
DATES = ["20251108", "20251231", "20261108", "20261116"]


def slc_map(date, bounds, n=800):
    safe = next((ROOT / "data" / "slc").glob(f"*_{date}T*.SAFE"))
    lat0, lon0, lat1, lon1 = bounds
    lats = np.linspace(lat1, lat0, n)[:, None] * np.ones((1, n))
    lons = np.ones((n, 1)) * np.linspace(lon0, lon1, n)[None, :]
    out = np.full((n, n), np.nan, np.float32)
    info = []
    for iw in ("iw1", "iw2", "iw3"):
        g = load_geogrid(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
        fit = fit_inverse_geo(g, loc.lat, loc.lon)
        z = np.load(OUT / f"{date}_{iw}.npz")
        E = z["E"]; c0, c1 = int(z["c0"]), int(z["c1"])
        if fit is None:
            info.append((iw, "нема сітки")); continue
        fn, rl, rp = fit
        y, x = fn(lats, lons)
        ok = (y >= 0) & (y < len(E) - 1) & (x >= c0) & (x < c1)
        info.append((iw, round(rl, 1), round(rp, 1), round(float(ok.mean()), 2)))
        yi = np.clip(np.rint(y).astype(int), 0, len(E) - 1)
        val = E[yi]
        sel = ok & np.isnan(out)
        out[sel] = val[sel]
    return out, info


def main():
    wins = {}
    for f in sorted(glob.glob(str(stack.windows_dir(loc) / "*.npz"))):
        z = np.load(f); name = Path(f).stem
        wins[name] = (z, stack._signature(name, z))
    groups = {}
    for n, (_, sig) in wins.items():
        if sig is not None:
            groups.setdefault(sig, []).append(n)
    rows, tiles = [], []
    for date in DATES:
        # знімок GRD цієї дати з найбільшим покриттям вікна
        cands = [n for n in wins if n.split("_")[4][:8] == date and wins[n][1] is not None]
        if not cands:
            print(date, "немає GRD-вікна"); continue
        n = max(cands, key=lambda k: float(wins[k][0]["coverage"]))
        sig = wins[n][1]
        names = groups[sig]
        dbs = [wins[k][0]["db"].astype(np.float32) for k in names]
        excess, ref = stack.compute_excess(dbs, with_ref=True)
        i = names.index(n)
        cand = excess[i]
        e2, sea = stack.second_pass(cand, ref, wins[n][0]["row"])
        S, info = slc_map(date, tuple(wins[n][0]["bounds"]))
        db = dbs[i]
        np.savez_compressed(OUT / f"proj_{date}.npz", S=S, cand=cand, e2=e2, sea=sea, db=db, bounds=np.array(wins[n][0]["bounds"]), name=n)
        ok = np.isfinite(S) & np.isfinite(cand) & np.isfinite(e2)
        def corr(a, b):
            return float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 1000 else float("nan")
        truth = S > 3
        def pr(pred):
            tp = np.sum(pred & truth & ok); fp = np.sum(pred & ~truth & ok); fn_ = np.sum(~pred & truth & ok)
            return round(float(tp / max(tp + fp, 1)), 2), round(float(tp / max(tp + fn_, 1)), 2)
        row = {"дата": date, "GRD": n[:42], "покриття SLC у вікні": round(float(np.isfinite(S).mean()), 2),
               "частка SLC E>3": round(float(np.mean(truth[ok])), 2) if ok.any() else None,
               "кореляція(SLC, кандидати)": round(corr(S, cand), 2), "кореляція(SLC, червоне)": round(corr(S, e2), 2),
               "кандидати E>3 (точність, повнота)": pr(cand > 3), "червоне E>3 (точність, повнота)": pr(e2 > 3), "геоприв'язка": info}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        # знімок: SAR | SLC | кандидати | червоне
        lo, hi = np.nanpercentile(db, [2, 98])
        g = (np.clip((db - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)
        def heat(a):
            t = np.clip(np.nan_to_num(a, nan=0) / 12, 0, 1)
            im = np.stack([t * 255, (1 - np.abs(t - 0.5) * 2) * 160, (1 - t) * 255], -1).astype(np.uint8)
            im[~np.isfinite(a)] = 0
            return im
        tile = np.concatenate([np.stack([g] * 3, -1), heat(S), heat(cand), heat(e2)], 1)
        tiles.append(tile[::2, ::2])
    Image.fromarray(np.concatenate(tiles, 0)).save(OUT / "validate.png")
    (OUT / "validate.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
