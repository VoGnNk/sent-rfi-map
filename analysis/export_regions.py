"""Карта «де супутник чує бігучу частоту» і порівняння місць із контрольним (захід Ірландії).

    .venv\\Scripts\\python.exe -X utf8 analysis\\export_regions.py      (після export_site.py для всіх точок із PLACES)
Вхід:  data/analysis/raw/signals/**, web/public/data/images/*/index.json, data/images/*/product.json (контури знімків)
Вихід: web/public/data/regions.json, types.json (чотири типи сигналу), а також поля all.near і all.types у web/public/data/raw/<точка>/summary.json
       та поле types у web/public/data/raw/<точка>/<дата>.json
Клітинка це середня за прольотами частка ехо-рядків із розгорткою, коли смуга супутника (~80 км) дивилась сюди.
Спільні для кількох місць знімки рахуємо раз, перекриття сусідніх записів одного прольоту теж.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import sweeptypes  # noqa: E402

SIG, OUT = ROOT / "data/analysis/raw/signals", ROOT / "web/public/data"
PLACES = ("kerch_bridge", "sevastopol", "belbek", "saky", "dzhankoi", "feodosia", "novorossiysk", "primorsko_akhtarsk",
          "melitopol", "berdiansk", "mariupol", "donetsk", "luhansk", "rostov", "tuapse", "morozovsk", "volgograd", "belgorod",
          "kursk", "engels", "moscow")
DLAT, DLON, MIN_N, MIN_PLACE, MIN_ROWS = 0.2, 0.3, 5, 10, 10
FAR = ("moscow", "engels", "kursk", "belgorod")   # глибина Росії: частка за цілими знімками
NEAR = (.25, .36)                       # вікно «дивився саме сюди»: ± градуси широти й довготи
AZOV, SPLIT = (46.3, 47.1, 35.7, 38.0), dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc).timestamp()
PID, T, LAT, LON, SW = range(5)


def frames() -> list[tuple]:
    """Знімки GRD: початок, кінець і чотири кути в порядку (початок ближній, початок дальній, кінець ближній, кінець дальній)."""
    out = []
    for d in (ROOT / "data/images").iterdir():
        m, f = re.search(r"_(\d{8}T\d{6})_(\d{8}T\d{6})_", d.name), d / "product.json"
        if not m or not f.exists():
            continue
        a, b = (calendar.timegm(time.strptime(x, "%Y%m%dT%H%M%S")) for x in m.groups())
        c = np.array(re.findall(r"(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)", json.loads(f.read_text(encoding="utf-8"))["footprint"]), float)[:4]
        c = c[np.argsort(-c[:, 1])]; n, s = c[:2], c[2:]
        n, s = n[np.argsort(-n[:, 0])], s[np.argsort(-s[:, 0])]   # спершу схід
        # ранок: летить на південь, дивиться на захід; вечір: на північ, дивиться на схід
        out.append((a, b, s[1], s[0], n[1], n[0]) if time.gmtime(a).tm_hour > 12 else (a, b, n[0], n[1], s[0], s[1]))
    return out


FR: list[tuple] | None = None


def rows_of(path: str) -> tuple[np.ndarray, list[dict]]:
    """(час, широта, довгота, є розгортка) для кожного ехо-рядка запису, місце це середина смуги; і чисті сплески з типом сигналу."""
    global FR
    FR = FR or frames()
    R = json.loads(Path(path).read_text(encoding="utf-8"))["rows"]
    t = np.array([r["t"] for r in R]); iw = np.array([int(r["iw"][2]) - 1 for r in R]); xy = np.full((len(t), 2), np.nan)
    c = [p for p in FR if p[0] < t.max() + 5 and p[1] > t.min() - 5]
    if c:
        j = np.abs(t[:, None] - np.array([(p[0] + p[1]) / 2 for p in c])).argmin(1)
        for q in np.unique(j):
            m, p = j == q, c[q]; u = ((t[m] - p[0]) / (p[1] - p[0]))[:, None]
            near, far = p[2] + (p[4] - p[2]) * u, p[3] + (p[5] - p[3]) * u
            xy[m] = np.where((u > -.4) & (u < 1.4), near + (far - near) * np.array([1 / 6, .5, 5 / 6])[iw[m]][:, None], np.nan)
    return np.column_stack([t, xy[:, 1], xy[:, 0], ["sweep" in r["kinds"] for r in R]]), sweeptypes.bursts(R)


def by_pass(G: np.ndarray, m: np.ndarray, nmin: int = 30) -> tuple[np.ndarray, np.ndarray]:
    """Номери прольотів і частка рядків із розгорткою в кожному."""
    if not m.any():
        return np.array([]), np.array([])
    u, i, n = np.unique(G[m, PID], return_inverse=True, return_counts=True); k = n >= nmin
    return u[k], (np.bincount(i, G[m, SW]) / n)[k]


def export_types(of: dict[tuple[str, str], str], B: dict[str, list[dict]], uniq: list[dict]) -> None:
    """Чотири типи сигналу: спільний графік, скільки знімків кожного місця мають кожен тип, і типи кожного знімка."""
    lo, step, n = .30, .005, 60
    h = np.histogram([b["rate"] for b in uniq], lo + step * np.arange(n + 1))[0]
    per = [[b["period"] for b in uniq if b["kind"] == k and b["period"]] for k in range(4)]
    (OUT / "types.json").write_text(json.dumps(dict(
        n=len(uniq), other=sum(b["kind"] is None for b in uniq), lo=lo, step=step, hist=h.tolist(),
        types=[dict(rate=c, n=k, period=[round(float(v)) for v in np.percentile(p, [25, 75])]) for c, k, p in zip(sweeptypes.CENTRES, sweeptypes.counts(uniq), per)]),
        separators=(",", ":")), encoding="utf-8")
    for loc in PLACES:
        got = []
        for (l, d), i in of.items():
            f = OUT / "raw" / loc / f"{d}.json"
            if l != loc or not f.exists():
                continue
            s = json.loads(f.read_text(encoding="utf-8")); s["types"] = sweeptypes.counts(B[i]); got.append(s["types"])
            f.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        sp = OUT / "raw" / loc / "summary.json"; s = json.loads(sp.read_text(encoding="utf-8"))
        s["all"]["types"] = [sum(g[k] > 0 for g in got) for k in range(4)]; s["all"]["typed"] = sum(any(g) for g in got)
        sp.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("типи", loc, s["all"]["types"], "знімків із типом", s["all"]["typed"], "з", len(got))
    print("сплесків", len(uniq), sweeptypes.counts(uniq), "інших", sum(b["kind"] is None for b in uniq), "поза графіком", len(uniq) - int(h.sum()))


def main() -> None:
    files, of = {}, {}
    for loc in PLACES:
        for i in json.loads((OUT / "images" / loc / "index.json").read_text(encoding="utf-8"))["items"]:
            f = (SIG if loc == "kerch_bridge" else SIG / loc) / f"{i['start'][:10].replace('-', '')}.json"
            if f.exists():
                files.setdefault(i["id"], str(f)); of[loc, f.stem] = i["id"]
    with ProcessPoolExecutor(4) as ex:
        done = dict(zip(files, ex.map(rows_of, files.values(), chunksize=8)))
    recs, uniq = sorted(done.values(), key=lambda r: r[0][:, 0].min()), []
    G, pid, last, start = [], -1, -1e9, []
    for r, bs in recs:   # записи одного прольоту йдуть підряд; повторену частину часу відкидаємо
        if r[:, 0].min() - last > 200:
            pid += 1; last = -1e9; start.append(r[:, 0].min())
        uniq += [b for b in bs if b["t"] > last]
        k = r[:, 0] > last; last = max(last, r[:, 0].max()); G.append(np.column_stack([np.full(k.sum(), pid), r[k]]))
    G = np.vstack(G); start = np.array(start); cells = []
    for y in np.arange(42.9, 57.1, DLAT):
        band = G[np.abs(G[:, LAT] - y - DLAT / 2) <= .25]
        for x in np.arange(31.2, 48.9, DLON):
            u, v = by_pass(band, np.abs(band[:, LON] - x - DLON / 2) <= .35, MIN_ROWS)
            if len(v) >= MIN_N:
                cells.append([round(float(y), 2), round(float(x), 2), round(float(v.mean()), 3), len(v)])
    places, few, seen = [], [], {}
    for loc in PLACES:
        ip = json.loads((OUT / "images" / loc / "index.json").read_text(encoding="utf-8"))
        u, v = by_pass(G, (np.abs(G[:, LAT] - ip["lat"]) <= NEAR[0]) & (np.abs(G[:, LON] - ip["lon"]) <= NEAR[1]))
        seen[loc] = (start[u.astype(int)], v) if len(v) else (np.array([]), v)
        near = dict(n=len(v), sweep=round(float(v.mean()), 4), days=round(float((v > .05).mean()), 3)) if len(v) >= MIN_PLACE else None
        since = dt.datetime.fromtimestamp(seen[loc][0].min(), dt.timezone.utc).strftime("%Y-%m") if near else None   # запис докачуємо частинами
        places.append(dict(id=loc, **near, **({"since": since} if since > "2025-06" else {}))) if near else few.append(loc)
        sp = OUT / "raw" / loc / "summary.json"; s = json.loads(sp.read_text(encoding="utf-8")); s["all"]["near"] = near
        sp.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    places.sort(key=lambda p: -p["sweep"])
    w = np.array([np.mean(["sweep" in r["kinds"] for r in json.loads(f.read_text(encoding="utf-8"))["rows"]]) for f in sorted((SIG / "control").glob("2*.json"))])
    places.append(dict(id="control", n=len(w), sweep=round(float(w.mean()), 4), days=round(float((w > .05).mean()), 3)))
    a, b, c, d = AZOV
    u, v = by_pass(G, (G[:, LAT] >= a) & (G[:, LAT] < b) & (G[:, LON] >= c) & (G[:, LON] < d)); late = start[u.astype(int)] >= SPLIT
    azov = dict(before=[int((v[~late] > .2).sum()), int((~late).sum())], after=[int((v[late] > .2).sum()), int(late.sum())])
    S = json.loads((OUT / "raw/donetsk/summary.json").read_text(encoding="utf-8")); yr = lambda y: round(float(np.mean([s["share"]["sweep"] for s in S["scenes"] if s["d"][:4] == y])), 4)
    donetsk = {"2025": yr("2025"), "2026": yr("2026"), "p": S["all"]["trend"]["p"]}   # цілі знімки з Донецьком
    whole = {p: json.loads((OUT / "raw" / p / "summary.json").read_text(encoding="utf-8"))["scenes"] for p in FAR}
    far = {p: dict(n=len(s), sweep=round(float(np.mean([x["share"]["sweep"] for x in s])), 4), top=max(x["share"]["sweep"] for x in s), loud=sum(x["share"]["sweep"] >= .03 for x in s)) for p, s in whole.items()}
    t0 = seen["rostov"][0].min()   # Ростов проти Криму за той самий час
    rostov = {p: dict(n=int((seen[p][0] >= t0).sum()), sweep=round(float(seen[p][1][seen[p][0] >= t0].mean()), 4)) for p in ("rostov", "saky", "kerch_bridge", "sevastopol")}
    vs = json.loads((OUT / "raw/volgograd/summary.json").read_text(encoding="utf-8"))["scenes"]; cut = "2026-07-15"   # помітно: понад 0,5% часу
    volg = {k: [sum(x["share"]["sweep"] >= .005 for x in g), len(g)] for k, g in (("before", [x for x in vs if x["d"] < cut]), ("after", [x for x in vs if x["d"] >= cut]))}
    kursk = {k: [sum(x["share"]["sweep"] >= .03 for x in g), len(g)] for k, g in (("before", [x for x in whole["kursk"] if x["d"] < "2025-06-01"]), ("after", [x for x in whole["kursk"] if x["d"] >= "2025-06-01"]))}
    day = lambda s: dt.datetime.fromtimestamp(s, dt.timezone.utc).date().isoformat()
    (OUT / "regions.json").write_text(json.dumps(dict(n=len(files), passes=len(start), evening=int(sum(time.gmtime(s).tm_hour > 12 for s in start)), first=day(start[0]), last=day(start[-1]),
                                                      dlat=DLAT, dlon=DLON, cells=cells, places=places, few=few, azov=azov, donetsk=donetsk, rostov=rostov, far=far, volgograd=volg, kursk=kursk)), encoding="utf-8")
    export_types(of, {i: b for i, (_, b) in done.items()}, uniq)
    print("знімків", len(files), "прольотів", len(start), "клітинок", len(cells), "Азов", azov, "Донецьк", donetsk, "мало прольотів:", few, "Ростов", rostov, "глибина", far, "Волгоград", volg, "Курськ", kursk)
    for p in places:
        print(p)


if __name__ == "__main__":
    main()
