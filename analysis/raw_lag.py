"""Зсув часу «RAW -> рядок GRD» по підсмугах: для кожної сцени моста шукаємо зсув, при якому підйом завади з RAW найкраще збігається
з GRD-кандидатом (перевищення над чистим рівнем стеку). Беремо лише сцени з відчутною завадою; підсумок: медіана найкращих зсувів на підсмугу."""
from __future__ import annotations
import collections, glob, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import raw_layer as R  # noqa: E402
from rfi_probe import stack  # noqa: E402

wins = {}
for f in sorted(glob.glob(str(ROOT / "data/windows/kerch_bridge/*.npz"))):
    z = np.load(f); n = Path(f).stem; wins[n] = (z, stack._signature(n, z))
groups = collections.defaultdict(list)
for n, (_, sig) in wins.items():
    if sig: groups[sig].append(n)
res = []
for sig, names in groups.items():
    if len(names) < stack.MIN_GROUP: continue
    cands = stack.compute_excess([wins[n][0]["db"].astype(np.float32) for n in names])
    for n, cand in zip(names, cands):
        date = n.split("_")[4][:8]
        ef = ROOT / "data/analysis/raw/echo" / f"{date}.npz"
        if not ef.exists(): continue
        echo = np.load(ef); z = wins[n][0]; shape = tuple(int(v) for v in z["shape"])
        if np.nanmean(cand) < 3.0: continue
        rt, _ = R.row_times(n, shape[0])
        col = z["col"]; ga = R.grd_annot(n)
        if ga is None: continue
        edges = ga[1]; sw = np.where(col <= edges[0], 1, np.where(col <= edges[1], 2, 3))
        main = int(np.bincount(sw[col > 0]).argmax()); frac = float((sw[col > 0] == main).mean())
        best = (None, -9)
        curve = []
        for lag in np.arange(-2.0, 4.01, 0.25):
            r = R.raw_pixel_map(z["row"], col, shape, rt, echo, lag, edges)
            m = np.isfinite(r) & np.isfinite(cand)
            c = np.corrcoef(r[m], np.clip(cand[m], -5, 40))[0, 1] if m.sum() > 100 and np.std(r[m]) > 0 else np.nan
            curve.append(c)
            if c == c and c > best[1]: best = (float(lag), float(c))
        res.append((date, n[:3], main, frac, best[0], best[1], float(np.nanmean(cand))))
print("сцен із завадою:", len(res))
for iw in (1, 2, 3):
    r = [x for x in res if x[2] == iw and x[3] > 0.8 and x[5] > 0.3]
    if r:
        l = np.array([x[4] for x in r]); print(f"IW{iw}: сцен {len(r)}, найкращий зсув: медіана {np.median(l):+.2f} с, 25-75%: {np.percentile(l,25):+.2f}..{np.percentile(l,75):+.2f}, кореляція в піку: медіана {np.median([x[5] for x in r]):.2f}")
    else:
        print(f"IW{iw}: сцен нема (>0.8 у підсмузі й кореляція >0.3), усього сцен у підсмузі: {sum(1 for x in res if x[2]==iw)}")
print("сцени:"); [print("  ", *x[:3], "частка %.2f зсув %+.2f кор %.2f cand %.1f" % x[3:]) for x in sorted(res)[:40]]
