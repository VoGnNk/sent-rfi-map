"""Великий аналіз завад за ехо-ознаками RAW усіх сцен точки: широка завада, вузькі лінії, повторюваність по супутниках, збіг із GRD."""
from __future__ import annotations
import collections, json, statistics as st, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
loc = sys.argv[1] if len(sys.argv) > 1 else "kerch_bridge"
idx = json.loads((ROOT / "web/public/data/images" / loc / "index.json").read_text(encoding="utf-8"))["items"]
meta = {i["start"][:10].replace("-", ""): i for i in idx}
ECHO = ROOT / "data/analysis/raw/echo"
LINE_PROM, WIDE = 6.0, 6.0

def runs(mask, t, gap=0.05):
    ix = np.flatnonzero(mask); out = []
    if not len(ix): return out
    s = p = ix[0]
    for i in ix[1:]:
        if t[i] - t[p] > gap: out.append((s, p)); s = i
        p = i
    out.append((s, p)); return out

rows, lines = [], []
for f in sorted(ECHO.glob("*.npz")):
    d = f.stem
    if d not in meta: continue
    m = meta[d]; z = np.load(f)
    r = {"date": d, "sat": m["sat"], "pass": m["pass"], "grd": m["window"]["mean_excess"], "esa": (m.get("esa") or {}).get("n_detected", 0) / max((m.get("esa") or {}).get("n_noise", 0) or 1, 1)}
    wide_s = tot_s = 0.0
    emax = 0.0
    for iw in ("iw1", "iw2", "iw3"):
        if f"{iw}_t" not in z.files: continue
        t = z[f"{iw}_t"]; E = z[f"{iw}_E"].astype(float); prom = z[f"{iw}_prom"].astype(float); fp = z[f"{iw}_fpk"].astype(float)
        dt_line = float(np.median(np.diff(t))) if len(t) > 2 else 0.0017
        w = np.nan_to_num(E, nan=0) >= WIDE
        wide_s += w.sum() * dt_line; tot_s += len(t) * dt_line; emax = max(emax, float(np.nanmax(E)))
        for a, b in runs(prom >= LINE_PROM, t):
            if b - a < 15: continue
            seg = slice(a, b + 1); ff = fp[seg][prom[seg] >= LINE_PROM]
            if np.std(ff) > 0.5 or abs(np.median(ff)) < 0.6: continue
            lines.append({"date": d, "sat": m["sat"], "iw": iw, "f": float(np.median(ff)), "dur": float(t[b] - t[a]), "prom": float(np.median(prom[seg])), "E": float(np.nanmedian(E[seg]))})
    r["wide_frac"] = wide_s / tot_s if tot_s else 0.0; r["emax"] = emax
    r["nlines"] = sum(1 for l in lines if l["date"] == d)
    rows.append(r)

print(f"Сцен з ознаками: {len(rows)} із {len(idx)}")
print("\n== Широка завада (частка часу з підйомом >= 6 дБ), за кварталами")
q = collections.defaultdict(list)
for r in rows: q[f"{r['date'][:4]}-Q{(int(r['date'][4:6])-1)//3+1}"].append(r)
for k in sorted(q): print(f"  {k}: n={len(q[k]):2d} середня частка {100*st.mean(x['wide_frac'] for x in q[k]):5.1f}% макс підйом {max(x['emax'] for x in q[k]):5.1f} дБ  сцен із лініями {sum(1 for x in q[k] if x['nlines'])}")
print("\n== За супутником / проходом")
for key in ("sat", "pass"):
    g = collections.defaultdict(list)
    for r in rows: g[r[key]].append(r)
    for k, v in sorted(g.items()): print(f"  {k}: n={len(v):2d} частка широкої {100*st.mean(x['wide_frac'] for x in v):5.1f}% ліній на сцену {st.mean(x['nlines'] for x in v):.2f}")
print("\n== Топ-10 сцен за часткою широкої завади")
for r in sorted(rows, key=lambda r: -r["wide_frac"])[:10]:
    print(f"  {r['date']} {r['sat']} {r['pass']} частка {100*r['wide_frac']:5.1f}%  макс {r['emax']:5.1f} дБ  GRD {r['grd']:.1f} дБ")
def corr(a, b):
    a, b = np.array(a), np.array(b); return float(np.corrcoef(a, b)[0, 1])
print("\n== Збіг із іншими мірами (n=%d)" % len(rows))
print("  частка широкої (RAW) vs наш GRD-шар: %+.2f" % corr([r["wide_frac"] for r in rows], [r["grd"] for r in rows]))
print("  частка широкої (RAW) vs ESA (частка виявлених): %+.2f" % corr([r["wide_frac"] for r in rows], [r["esa"] for r in rows]))
print("\n== Вузькі лінії: %d знайдено у %d сценах" % (len(lines), len({l['date'] for l in lines})))
for iw in ("iw1", "iw2", "iw3"):
    ls = [l for l in lines if l["iw"] == iw]
    if not ls: continue
    h = collections.Counter(round(l["f"] / 1.0) for l in ls)
    print(f"  {iw.upper()}: {len(ls)} ліній; найчастіші частоти (МГц, к-сть ліній / к-сть дат / супутники):")
    for fr, n in h.most_common(6):
        sel = [l for l in ls if round(l["f"]) == fr]
        print(f"     {fr:+4d}: {n:3d} / {len({l['date'] for l in sel}):2d} дат / {dict(collections.Counter(l['sat'] for l in sel))}")
json.dump({"rows": rows, "lines": lines}, open(ROOT / "data/analysis/raw/summary_all.json", "w", encoding="utf-8"), ensure_ascii=False)
