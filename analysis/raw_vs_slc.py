"""Звіряє шумові вимірювання RAW (поверхні нема) з мірою SLC (надлишок підлоги, Ec) у ті самі моменти часу.
Для кожного шумового вимірювання: медіана Ec у рядках SLC цієї підсмуги в межах ±1,5 с від моменту вимірювання."""
from __future__ import annotations
import datetime as dt, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import load_annotation  # noqa: E402

noise = json.loads((ROOT / "data" / "analysis" / "raw" / "noise.json").read_text(encoding="utf-8"))
X, Y, rows = [], [], []
for date in sorted({n["date"] for n in noise}):
    safe = next((ROOT / "data" / "slc").glob(f"*_{date}T*.SAFE"), None)
    if safe is None:
        continue
    for iw in ("iw1", "iw2", "iw3"):
        info = load_annotation(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
        z = np.load(ROOT / "data" / "analysis" / "slc" / f"{date}_{iw}.npz")
        E = z["Ec"] if "Ec" in z.files else z["E"]
        lpb = info.lines_per_burst
        # час рядка: початок бурсту + (рядок у бурсті) * крок по азимуту
        tb = [dt.datetime.fromisoformat(b["time"]) for b in info.bursts]
        for m in (m for m in noise if m["date"] == date and m["iw"] == iw.upper()):
            h, mi, s = m["t"].split(":")
            T = dt.datetime(int(date[:4]), int(date[4:6]), int(date[6:]), int(h), int(mi)) + dt.timedelta(seconds=float(s))
            vals = []
            for b, t0 in enumerate(tb):
                ys = np.arange(lpb)
                tt = np.array([(t0 + dt.timedelta(seconds=float(k) * info.az_dt) - T).total_seconds() for k in (0, lpb - 1)])
                if tt[1] < -1.5 or tt[0] > 1.5:
                    continue
                y0 = int(np.clip(((-1.5 - tt[0]) / info.az_dt), 0, lpb - 1)); y1 = int(np.clip(((1.5 - tt[0]) / info.az_dt), 0, lpb - 1))
                seg = E[b * lpb + y0 : b * lpb + y1 + 1]
                vals += [v for v in seg if np.isfinite(v)]
            if vals:
                e = float(np.median(vals))
                X.append(m["excess_dB"]); Y.append(e)
                rows.append((date, iw, m["t"], m["excess_dB"], round(e, 1)))
X, Y = np.array(X), np.array(Y)
print("вимірювань:", len(X))
for r in rows:
    print(*r)
if len(X) > 5:
    print("кореляція RAW-надлишку і SLC-надлишку: %.2f" % np.corrcoef(X, Y)[0, 1])
    for lo, hi in ((-9, 3), (3, 10), (10, 99)):
        m = (X >= lo) & (X < hi)
        if m.any():
            print(f"RAW надлишок {lo}..{hi} дБ: n={int(m.sum())}, SLC Ec медіана {np.median(Y[m]):.1f} дБ")
