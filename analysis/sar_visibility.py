"""Перевірка гіпотези «вузькі лінії = взаємні завади від іншого C-діапазонного SAR-супутника» (RADARSAT-2, RCM-1/2/3, Gaofen-3).

Орбіти: поточні TLE з CelesTrak (data/orbits/*.tle), SGP4 назад у часі до часу кожного знімка (похибка за рік ≈ ±200 с і ≈ 100 км, перевірено на
відомих прольотах Sentinel-1C), тому порівняння тільки на рівні сцени: мінімальна відстань підсупутникової точки до мосту в ±150 с від початку знімка.
Результат порівнює частку сцен із «близьким» іншим SAR для сцен з позитивними лініями (+9..+15 МГц), негативними (-20..-3), широкою завадою і без них.
"""
from __future__ import annotations
import collections, datetime as dt, json, math
from pathlib import Path
import numpy as np
from sgp4.api import Satrec, jday

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = (45.31, 36.51)
CLOSE_KM = 1200.0


def load(path):
    L = open(path).read().splitlines(); out = {}
    for i in range(0, len(L) - 2, 3):
        out[L[i].strip()] = Satrec.twoline2rv(L[i + 1], L[i + 2])
    return out


def sub(sat, t):
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    e, r, _ = sat.sgp4(jd, fr)
    if e: return None
    d = jd + fr - 2451545.0; g = math.radians((280.46061837 + 360.98564736629 * d) % 360)
    x = r[0] * math.cos(g) + r[1] * math.sin(g); y = -r[0] * math.sin(g) + r[1] * math.cos(g)
    return math.degrees(math.atan2(r[2], math.hypot(x, y))), math.degrees(math.atan2(y, x))


def dist(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


sats = {}
for f in ("RADARSAT-2", "RCM", "GAOFEN-3"):
    for k, v in load(ROOT / "data/orbits" / f"{f}.tle").items():
        if "DEB" not in k: sats[k] = v
S = json.loads((ROOT / "data/analysis/raw/summary_all.json").read_text(encoding="utf-8"))
rows = {r["date"]: r for r in S["rows"]}; L = S["lines"]
idx = {i["start"][:10].replace("-", ""): i["start"] for i in json.loads((ROOT / "web/public/data/images/kerch_bridge/index.json").read_text(encoding="utf-8"))["items"]}
res = {}
for d, r in rows.items():
    t0 = dt.datetime.fromisoformat(idx[d].replace("Z", "")) + dt.timedelta(seconds=12)
    near = {}
    for name, sat in sats.items():
        m = min(dist(sub(sat, t0 + dt.timedelta(seconds=k)), BRIDGE) for k in range(-150, 151, 10) if sub(sat, t0 + dt.timedelta(seconds=k)))
        near[name] = m
    nm = min(near, key=near.get)
    pos = any(l["date"] == d and 9 <= l["f"] <= 15 for l in L); neg = any(l["date"] == d and -20 <= l["f"] <= -3 for l in L)
    res[d] = dict(min_km=near[nm], who=nm, pos=pos, neg=neg, wide=r["wide_frac"], nl=r["nlines"])
v = list(res.values()); mk = np.array([x["min_km"] for x in v])
print(f"сцен: {len(v)}; частка часу, коли хоч один інший C-SAR у межах {CLOSE_KM:.0f} км від мосту: {100*np.mean(mk<CLOSE_KM):.0f}% (базовий рівень)")
for label, f in (("є позитивна лінія", lambda x: x["pos"]), ("немає позитивної", lambda x: not x["pos"]), ("є негативна лінія", lambda x: x["neg"]), ("немає негативної", lambda x: not x["neg"]),
                 ("широка завада у верхній третині", lambda x: x["wide"] >= np.percentile([y["wide"] for y in v], 67)), ("широка у нижній третині", lambda x: x["wide"] <= np.percentile([y["wide"] for y in v], 33))):
    g = [x for x in v if f(x)]
    print(f"  {label:34s} n={len(g):2d}  інший SAR поряд: {100*np.mean([x['min_km']<CLOSE_KM for x in g]):3.0f}%   медіана мін. відстані {np.median([x['min_km'] for x in g]):5.0f} км")
c = collections.Counter(x["who"].split("-")[0] if x["min_km"] < CLOSE_KM else "-" for x in v); print("хто поряд:", dict(c))
print("кореляція «широка частка» з близькістю (1/відстань): %+.2f" % np.corrcoef([x["wide"] for x in v], [1 / max(x["min_km"], 100) for x in v])[0, 1])
