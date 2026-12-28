"""Картинки для README: docs/heatmap.png (де чути бігучу частоту) і docs/signals.png (приклади спектрограм). Дані лише з web/public/data.

    .venv\\Scripts\\python.exe -X utf8 analysis\\readme_figures.py      (після export_regions.py)
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
D, OUT = ROOT / "web/public/data", ROOT / "docs"
HEAT = [(0.02, "#cfe0f3", "0–2%"), (0.05, "#a3c4e6", "2–5%"), (0.1, "#6d9fd3", "5–10%"), (0.2, "#3a74b4", "10–20%"), (1, "#123f78", "over 20%")]
INK, SUB = "#1a1a19", "#5a5f63"


def font(n: int, bold: bool = False) -> ImageFont.ImageFont:
    for f in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default(n)


# назва, широта, довгота, бік підпису
TOWNS = [("Moscow", 55.76, 37.62, "r"), ("Kursk", 51.73, 36.19, "l"), ("Belgorod", 50.60, 36.60, "r"), ("Engels", 51.48, 46.21, "l"), ("Volgograd", 48.71, 44.51, "r"),
         ("Morozovsk", 48.31, 41.80, "r"), ("Luhansk", 48.57, 39.31, "r"), ("Donetsk", 48.02, 37.80, "l"), ("Rostov", 47.24, 39.70, "r"), ("Mariupol", 47.10, 37.54, "l"),
         ("Melitopol", 46.85, 35.37, "l"), ("Sevastopol", 44.62, 33.53, "l"), ("Saky", 45.09, 33.60, "l"), ("Crimean Bridge", 45.31, 36.51, "r"), ("Novorossiysk", 44.72, 37.77, "r"), ("Tuapse", 44.10, 39.07, "r")]


def heatmap() -> None:
    r = json.loads((D / "regions.json").read_text(encoding="utf-8"))
    x0, x1, y0, y1, w, top = 29.6, 48.95, 42.7, 57.2, 1200, 96
    h = int(w * (y1 - y0) / ((x1 - x0) * np.cos(np.radians(49)))); im = Image.new("RGB", (w, top + h + 56), "white"); d = ImageDraw.Draw(im)
    px, py = (lambda x: (x - x0) / (x1 - x0) * w), (lambda y: top + (y1 - y) / (y1 - y0) * h)
    d.rectangle([0, top, w, top + h], fill="#f3f3f0")
    for lon in range(30, 49, 2): d.line([px(lon), top, px(lon), top + h], fill="#e4e4df"); d.text((px(lon) + 3, top + h - 22), f"{lon}°E", fill=SUB, font=font(14))
    for lat in range(44, 57, 2): d.line([0, py(lat), w, py(lat)], fill="#e4e4df"); d.text((6, py(lat) - 20), f"{lat}°N", fill=SUB, font=font(14))
    for y, x, v, _ in r["cells"]:
        d.rectangle([px(x), py(y + r["dlat"]), px(x + r["dlon"]), py(y)], fill=next(c for m, c, _ in HEAT if v <= m))
    f = font(19)
    for n, la, lo, side in TOWNS:
        a, b = px(lo), py(la); d.ellipse([a - 6, b - 6, a + 6, b + 6], fill=INK, outline="white", width=2)
        t = d.textlength(n, font=f); q = a + 11 if side == "r" else a - 11 - t; bb = d.textbbox((q, b - 14), n, font=f)
        d.rounded_rectangle([bb[0] - 4, bb[1] - 2, bb[2] + 4, bb[3] + 3], 3, fill="white"); d.text((q, b - 14), n, fill=INK, font=f)
    d.text((8, 8), "How often Sentinel-1 hears a sweeping signal while looking at each area", fill=INK, font=font(27, True))
    d.text((8, 50), f"{r['n']} images, {r['passes']} passes, {r['first']} to {r['last']}. Share of time, each image counted once.", fill=SUB, font=font(19))
    q = w - 178; d.rounded_rectangle([q - 14, top + 14, w - 14, top + 30 + 30 * len(HEAT)], 6, fill="white")
    for i, (_, c, t) in enumerate(HEAT): d.rectangle([q, top + 28 + i * 30, q + 24, top + 48 + i * 30], fill=c); d.text((q + 34, top + 24 + i * 30), t, fill=INK, font=font(18))
    d.text((8, top + h + 14), "A cell shows where the satellite was looking (to within about 80 km), not where a transmitter stands. Grey: fewer than 5 passes.", fill=SUB, font=font(18))
    im.save(OUT / "heatmap.png", optimize=True)


def example(loc: str, kind: str, ok=lambda e: True) -> tuple:
    c = []
    for f in (D / "raw" / loc).glob("2*.json"):
        j = json.loads(f.read_text(encoding="utf-8")); c += [(e["info"], j["d"], e) for e in j["examples"] if e["kind"] == kind and ok(e)]
    snr = lambda e: e["sweep"]["snr"] if kind == "sweep" else e["cw"][0][1] if kind == "cw" else e["pulse"][0]["snr"]
    return max(c, key=lambda x: snr(x[0]))[1:]


def signals() -> None:
    two = lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and s["period"] and s["hi"] - s["lo"] > 25
    P = [("Sawtooth sweep", "Crimean Bridge", *example("kerch_bridge", "sweep", lambda e: two(e) and abs(e["info"]["sweep"]["down"]) > 2.5 * e["info"]["sweep"]["up"]), "kerch_bridge"),
         ("Triangular sweep", "Morozovsk", *example("morozovsk", "sweep", lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and .7 < -s["down"] / s["up"] < 1.4), "morozovsk"),
         ("Steady frequency", "Crimean Bridge", *example("kerch_bridge", "cw", lambda e: not e["info"].get("sweep")), "kerch_bridge"),
         ("Radar pulse", "Crimean Bridge", *example("kerch_bridge", "pulse"), "kerch_bridge")]
    w, h, gx, gy, L, T = 520, 270, 84, 110, 74, 58; im = Image.new("RGB", (L + 2 * w + gx + 16, T + 2 * h + gy + 50), "white"); d = ImageDraw.Draw(im)
    for i, (t, place, day, e, loc) in enumerate(P):
        x, y = L + (i % 2) * (w + gx), T + (i // 2) * (h + gy)
        f = next(p for p in (D / "signals" / loc / e["img"], D / "signals" / e["img"]) if p.exists())
        im.paste(Image.open(f).convert("RGB").resize((w, h), Image.LANCZOS), (x, y)); d.text((x, y - 46), t, fill=INK, font=font(21, True)); d.text((x + d.textlength(t, font=font(21, True)) + 12, y - 42), f"{place}, {day}", fill=SUB, font=font(17))
        for v, yy in ((e["f1"], y), (e["f0"], y + h - 20)): s = f"{v:.0f}"; d.text((x - 8 - d.textlength(s, font=font(16)), yy), s, fill=SUB, font=font(16))
        d.text((x - 8 - d.textlength("MHz", font=font(16)), y + h / 2 - 10), "MHz", fill=SUB, font=font(16))
        d.text((x, y + h + 6), "0", fill=SUB, font=font(16)); s = f"{e['us']:.0f} µs"; d.text((x + w - d.textlength(s, font=font(16)), y + h + 6), s, fill=SUB, font=font(16))
        print(t, place, day, e["img"], e["info"])
    im.save(OUT / "signals.png", optimize=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True); heatmap(); signals()
