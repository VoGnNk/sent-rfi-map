"""Карта «де супутник чує бігучу частоту» і порівняння місць із контрольним (захід Ірландії).

    .venv\\Scripts\\python.exe -X utf8 analysis\\export_regions.py      (після export_site.py для моста, saky та novorossiysk)
Вхід:  data/analysis/raw/signals/**, data/images/*/product.json (контури знімків), web/public/data/raw/*/summary.json
Вихід: web/public/data/regions.json
Клітинка це середня частка ехо-рядків із розгорткою, коли смуга супутника (~80 км) дивилась сюди. Спільні для кількох місць знімки рахуємо раз.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SIG, OUT = ROOT / "data/analysis/raw/signals", ROOT / "web/public/data"
PLACES = {"kerch_bridge": SIG, "saky": SIG / "saky", "novorossiysk": SIG / "novorossiysk"}
DLAT, DLON, MIN_N, PIECE = 0.2, 0.3, 5, 3.0


def frames() -> list[tuple]:
    """Знімки GRD ранкових (спадних) прольотів: початок, кінець, північ-схід, північ-захід, південь-схід, південь-захід."""
    out = []
    for d in (ROOT / "data/images").iterdir():
        m, f = re.search(r"_(\d{8}T\d{6})_(\d{8}T\d{6})_", d.name), d / "product.json"
        if not m or not f.exists():
            continue
        a, b = (calendar.timegm(time.strptime(x, "%Y%m%dT%H%M%S")) for x in m.groups())
        c = np.array(re.findall(r"(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)", json.loads(f.read_text(encoding="utf-8"))["footprint"]), float)[:4]
        c = c[np.argsort(-c[:, 1])]; n, s = c[:2], c[2:]
        n, s = n[np.argsort(-n[:, 0])], s[np.argsort(-s[:, 0])]
        out.append((a, b, n[0], n[1], s[0], s[1]))
    return out


def main() -> None:
    fr, seen, pts = frames(), [], []
    for folder in PLACES.values():
        for f in sorted(folder.glob("2*.json")):
            rows = json.loads(f.read_text(encoding="utf-8"))["rows"]
            t = np.array([r["t"] for r in rows]); t0 = t.min()
            if any(abs(t0 - u) < 25 for u in seen) or dt.datetime.fromtimestamp(t0, dt.timezone.utc).hour > 6:
                continue
            c = [p for p in fr if p[0] < t.max() + 5 and p[1] > t0 - 5]
            if not c:
                continue
            seen.append(t0); iw = np.array([int(r["iw"][2]) - 1 for r in rows]); sw = np.array(["sweep" in r["kinds"] for r in rows])
            for i in range(3):
                ti, si = t[iw == i], sw[iw == i]
                for a in np.arange(ti.min(), ti.max(), PIECE):
                    k = (ti >= a) & (ti < a + PIECE); mid = a + PIECE / 2
                    if k.sum() < 5:
                        continue
                    p = min(c, key=lambda q: abs(mid - (q[0] + q[1]) / 2)); u = (mid - p[0]) / (p[1] - p[0])
                    if not -.4 < u < 1.4:
                        continue
                    near, far = p[2] + (p[4] - p[2]) * u, p[3] + (p[5] - p[3]) * u   # ближній край на сході: IW1
                    x, y = near + (far - near) * (1 / 6, .5, 5 / 6)[i]
                    pts.append((y, x, si[k].mean(), t0))
    G = np.array(pts); cells = []
    for y in np.arange(42.9, 47.1, DLAT):
        for x in np.arange(31.2, 40.8, DLON):
            m = (abs(G[:, 0] - y - DLAT / 2) <= .25) & (abs(G[:, 1] - x - DLON / 2) <= .35); n = len(np.unique(G[m, 3]))
            if n >= MIN_N:
                cells.append([round(float(y), 2), round(float(x), 2), round(float(G[m, 2].mean()), 3), n])
    places = []
    for k in PLACES:
        a = json.loads((OUT / "raw" / k / "summary.json").read_text(encoding="utf-8")); w = np.array([s["share"]["sweep"] for s in a["scenes"]])
        places.append(dict(id=k, n=len(w), sweep=round(float(w.mean()), 4), days=round(float((w > .01).mean()), 3), trend=a["all"]["trend"]))
    w = np.array([np.mean(["sweep" in r["kinds"] for r in json.loads(f.read_text(encoding="utf-8"))["rows"]]) for f in sorted((SIG / "control").glob("2*.json"))])
    places.append(dict(id="control", n=len(w), sweep=round(float(w.mean()), 4), days=round(float((w > .01).mean()), 3)))
    day = lambda u: dt.datetime.fromtimestamp(u, dt.timezone.utc).date().isoformat()
    (OUT / "regions.json").write_text(json.dumps(dict(n=len(seen), first=day(min(seen)), last=day(max(seen)), dlat=DLAT, dlon=DLON, cells=cells, places=places)), encoding="utf-8")
    print("незалежних знімків", len(seen), "клітинок", len(cells), places)


if __name__ == "__main__":
    main()
