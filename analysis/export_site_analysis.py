"""Стискає результати RAW-аналізу моста в малий JSON для вкладки «Аналіз завад» (web/src/analysisData.json, потрапляє на сайт разом з кодом)."""
import collections, json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
S = json.loads((ROOT / "data/analysis/raw/summary_all.json").read_text(encoding="utf-8"))
rows, lines = S["rows"], S["lines"]
iso = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
scenes = [dict(d=iso(r["date"]), sat=r["sat"], pass_=r["pass"], wide=round(r["wide_frac"], 3), emax=round(r["emax"], 1),
               esa=round(r["esa"], 3), grd=round(r["grd"], 2), nl=r["nlines"]) for r in rows]
byq = collections.defaultdict(list)
for r in rows:
    byq[f'{r["date"][:4]}-Q{(int(r["date"][4:6]) - 1) // 3 + 1}'].append(r["wide_frac"])
quarters = [dict(q=k, n=len(v), wide=round(float(np.mean(v)), 3)) for k, v in sorted(byq.items())]
ln = [dict(d=iso(l["date"]), sat=l["sat"], iw=l["iw"].upper(), mhz=round(l["f"], 2), ghz=round(5.405 + l["f"] / 1000, 4), dur=round(l["dur"], 3)) for l in lines]
grp = collections.defaultdict(lambda: [0, 0, 0])
for r in rows:
    k = (r["date"][:4], r["sat"]); grp[k][0] += 1
    ls = [l for l in lines if l["date"] == r["date"]]
    grp[k][1] += any(9 <= l["f"] <= 15 for l in ls); grp[k][2] += any(-20 <= l["f"] <= -3 for l in ls)
share = [dict(y=y, sat=s, n=v[0], pos=round(v[1] / v[0], 2), neg=round(v[2] / v[0], 2)) for (y, s), v in sorted(grp.items()) if v[0] >= 5]
out = dict(scenes=scenes, quarters=quarters, lines=ln, share=share, n_scenes=len(rows), n_lines=len(lines),
           dur_median=round(float(np.median([l["dur"] for l in lines])), 2), dur_max=round(float(max(l["dur"] for l in lines)), 2))
p = ROOT / "web/src/analysisData.json"; p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(p.stat().st_size // 1024, "КБ", out["n_scenes"], "сцен", out["n_lines"], "ліній"); print(quarters); print(share)
