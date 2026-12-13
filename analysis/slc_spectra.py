"""Малює спектральний надлишок (сильне вікно / чисте вікно, лише темні сегменти) для всіх сцен і підсмуг та рахує зайняту смугу."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "analysis" / "slc"
scenes = [("20251108", "08.11.2025 · S1A вечір · «спокійно»"), ("20251231", "31.12.2025 · S1C ранок · «середньо»"),
          ("20261108", "08.11.2026 · S1C ранок · «сильно»"), ("20261116", "16.11.2026 · S1C вечір · «сильно»")]
BW = {"iw1": 56.5, "iw2": 48.3, "iw3": 42.8}
W, H, PAD = 420, 230, 46
img = Image.new("RGB", (3 * W, 4 * H + 30), "white")
dr = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("arial.ttf", 13); fb = ImageFont.truetype("arialbd.ttf", 14)
except Exception:  # noqa: BLE001
    font = fb = ImageFont.load_default()
rows = []
for si, (d, lab) in enumerate(scenes):
    for wi, iw in enumerate(("iw1", "iw2", "iw3")):
        z = np.load(D / f"{d}_{iw}.npz")
        f, r = z["f"], z["ratio"]
        half = BW[iw] / 2 * 0.9
        m = np.abs(f) < half
        sm = np.convolve(r, np.ones(9) / 9, mode="same")
        peak = float(sm[m].max())
        occ = f[m][sm[m] >= peak - 3]
        occ_bw = float(occ.max() - occ.min()) if len(occ) else 0.0
        centre = float((occ.max() + occ.min()) / 2) if len(occ) else 0.0
        frac = float(np.mean(sm[m] >= peak - 3))
        rows.append({"d": d, "iw": iw, "peak": round(peak, 1), "bw_occupied_MHz": round(occ_bw, 1), "occupied_share": round(frac, 2),
                     "centre_offset_MHz": round(centre, 1), "band_MHz": BW[iw]})
        x0, y0 = wi * W, si * H + 30
        dr.rectangle([x0 + PAD, y0 + 18, x0 + W - 10, y0 + H - 30], outline=(180, 180, 180))
        lo, hi = -5, 30
        def X(v): return x0 + PAD + (v + 32) / 64 * (W - PAD - 10)
        def Y(v): return y0 + H - 30 - (np.clip(v, lo, hi) - lo) / (hi - lo) * (H - 48)
        for g in (0, 10, 20, 30):
            dr.line([X(-32), Y(g), X(32), Y(g)], fill=(225, 225, 225)); dr.text((x0 + 8, Y(g) - 7), f"{g}", fill=(90, 90, 90), font=font)
        dr.rectangle([X(-BW[iw] / 2), y0 + 18, X(BW[iw] / 2), y0 + H - 30], outline=(120, 160, 255))
        pts = [(X(a), Y(b)) for a, b in zip(f[m], sm[m])]
        dr.line(pts, fill=(200, 30, 30), width=2)
        dr.text((x0 + PAD, y0 + 2), f"{iw.upper()}  смуга {BW[iw]:.0f} МГц  пік {peak:.0f} дБ  зайнято ≈{occ_bw:.0f} МГц", fill=(30, 30, 30), font=font)
        dr.text((x0 + W // 2 - 40, y0 + H - 22), "зсув від 5,405 ГГц, МГц", fill=(90, 90, 90), font=font)
    dr.text((8, si * H + 8 + 0), lab, fill=(0, 0, 0), font=fb) if False else None
for si, (d, lab) in enumerate(scenes):
    dr.rectangle([0, si * H + 30 - 30 + 0, 3 * W, si * H + 30 - 12], fill=(238, 238, 238)) if si else None
    dr.text((8, si * H + 30 - 24 if si else 6), lab, fill=(0, 0, 0), font=fb)
out = ROOT / "web" / "public" / "slc_spectra.png"
img.save(out)
(D / "bandwidth.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
print("ok", out)
for r in rows:
    print(r)
