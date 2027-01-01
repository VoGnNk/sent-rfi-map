"""Картинки для README: docs/heatmap.png (де чути бігучу частоту) і docs/signals.png (приклади спектрограм), обидві двома мовами.

    .venv\\Scripts\\python.exe -X utf8 analysis\\readme_figures.py      (після export_regions.py, basemap.py і glow.py)
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
D, OUT = ROOT / "web/public/data", ROOT / "docs"
INK, SUB = "#1a1a19", "#5a5f63"


def font(n: int, bold: bool = False) -> ImageFont.ImageFont:
    for f in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default(n)


# українською, англійською, широта, довгота, бік підпису
TOWNS = [("Москва", "Moscow", 55.76, 37.62, "r"), ("Курськ", "Kursk", 51.73, 36.19, "l"), ("Бєлгород", "Belgorod", 50.60, 36.60, "r"), ("Енгельс", "Engels", 51.48, 46.21, "l"), ("Волгоград", "Volgograd", 48.71, 44.51, "r"),
         ("Луганськ", "Luhansk", 48.57, 39.31, "r"), ("Донецьк", "Donetsk", 48.02, 37.80, "l"), ("Ростов", "Rostov", 47.24, 39.70, "r"), ("Маріуполь", "Mariupol", 47.10, 37.54, "l"), ("Київ", "Kyiv", 50.45, 30.52, "r"), ("Харків", "Kharkiv", 49.99, 36.23, "l"),
         ("Мелітополь", "Melitopol", 46.85, 35.37, "l"), ("Севастополь", "Sevastopol", 44.62, 33.53, "l"), ("Саки", "Saky", 45.09, 33.60, "l"), ("Кримський міст", "Crimean Bridge", 45.31, 36.51, "r"), ("Новоросійськ", "Novorossiysk", 44.72, 37.77, "r")]
MONTHS = {"uk": "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split(), "en": "January February March April May June July August September October November December".split()}
nice = lambda d, lang: f"{int(d[8:])} {MONTHS[lang][int(d[5:7]) - 1]} {d[:4]}"


def heatmap(lang: str) -> None:
    """Та сама карта, що на сайті (web/public/map/overview_heat.webp), з лініями рівня, підписами й легендою."""
    from basemap import merc
    from glow import LEVELS, STOPS
    r, m = json.loads((D / "regions.json").read_text(encoding="utf-8")), json.loads((ROOT / "web/src/mapdata.json").read_text(encoding="utf-8"))
    uk, im = lang == "uk", Image.open(ROOT / "web/public/map/overview_heat.webp").convert("RGB")
    (s, w), (n, e) = m["sheets"]["overview"]; x0, y0 = merc(w, n); x1, y1 = merc(e, s); IW, IH = im.size
    px = lambda la, lo: ((merc(lo, la)[0] - x0) / (x1 - x0) * IW, (merc(lo, la)[1] - y0) / (y1 - y0) * IH)
    l, t = map(int, px(56.5, 29.9)); q, b = map(int, px(43.3, 47.4)); k = 1400 / (q - l); top, W, H = 92, 1400, int((b - t) * k)
    im = im.crop((l, t, q, b)).resize((W, H), Image.LANCZOS); d = ImageDraw.Draw(im); at = lambda la, lo: tuple((v - o) * k for v, o in zip(px(la, lo), (l, t)))
    for c in m["lines"]: d.line([at(*z) for z in c["p"]], fill="#ffffff", width={5: 1, 10: 2, 20: 3}[c["v"]], joint="curve")
    f = font(21)
    for a, c, la, lo, side in TOWNS:
        name = a if uk else c; x, y = at(la, lo); tw = d.textlength(name, font=f); z = x + 12 if side == "r" else x - 12 - tw
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill="#101314", outline="white", width=2); d.text((z, y - 14), name, fill="white", font=f, stroke_width=3, stroke_fill="#101314")
    out = Image.new("RGB", (W, top + H), "#101314"); out.paste(im, (0, top)); d = ImageDraw.Draw(out)
    d.text((18, 10), "Як часто Sentinel-1 чує бігучу частоту, коли дивиться на місце" if uk else "How often Sentinel-1 hears a sweeping signal while looking at a place", fill="white", font=font(29, True))
    a, c = nice(r["first"], lang), nice(r["last"], lang)
    d.text((18, 52), f"Знімків: {r['n']}, прольотів: {r['passes']}, {a} – {c}. Темні ділянки: менше 5 прольотів." if uk else f"{r['n']} images, {r['passes']} passes, {a} to {c}. Dark areas: fewer than 5 passes.", fill="#c3cacd", font=font(20))
    x = W - 420; d.rectangle([x - 16, top + 14, W - 14, top + 54], fill="#101314")
    for v in (*LEVELS, .30):
        d.rectangle([x, top + 26, x + 26, top + 42], fill=next(c for z, c, _ in STOPS if z == v)) if any(z == v for z, _, _ in STOPS) else d.rectangle([x, top + 26, x + 26, top + 42], fill=(154, 72, 0))
        d.text((x + 34, top + 19), f"{v * 100:.0f}%", fill="white", font=font(19)); x += 100
    out.quantize(200, dither=Image.Dither.FLOYDSTEINBERG).save(OUT / ("heatmap_uk.png" if uk else "heatmap.png"), optimize=True)


def example(loc: str, kind: str, ok=lambda e: True) -> tuple:
    c = []
    for f in (D / "raw" / loc).glob("2*.json"):
        j = json.loads(f.read_text(encoding="utf-8")); c += [(e["info"], j["d"], e) for e in j["examples"] if e["kind"] == kind and ok(e)]
    snr = lambda e: e["sweep"]["snr"] if kind == "sweep" else e["cw"][0][1] if kind == "cw" else e["pulse"][0]["snr"]
    return max(c, key=lambda x: snr(x[0]))[1:]


def signals(lang: str) -> None:
    uk = lang == "uk"
    two = lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and s["period"] and s["hi"] - s["lo"] > 25
    P = [("Пилка" if uk else "Sawtooth sweep", "Кримський міст" if uk else "Crimean Bridge", *example("kerch_bridge", "sweep", lambda e: two(e) and abs(e["info"]["sweep"]["down"]) > 2.5 * e["info"]["sweep"]["up"]), "kerch_bridge"),
         ("Трикутник" if uk else "Triangular sweep", "Морозовськ" if uk else "Morozovsk", *example("morozovsk", "sweep", lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and .7 < -s["down"] / s["up"] < 1.4), "morozovsk"),
         ("Стала частота" if uk else "Steady frequency", "Кримський міст" if uk else "Crimean Bridge", *example("kerch_bridge", "cw", lambda e: not e["info"].get("sweep")), "kerch_bridge"),
         ("Імпульс радара" if uk else "Radar pulse", "Кримський міст" if uk else "Crimean Bridge", *example("kerch_bridge", "pulse"), "kerch_bridge")]
    w, h, gx, gy, L, T = 520, 270, 84, 110, 74, 58; im = Image.new("RGB", (L + 2 * w + gx + 16, T + 2 * h + gy + 50), "white"); d = ImageDraw.Draw(im)
    for i, (t, place, day, e, loc) in enumerate(P):
        x, y = L + (i % 2) * (w + gx), T + (i // 2) * (h + gy)
        f = next(p for p in (D / "signals" / loc / e["img"], D / "signals" / e["img"]) if p.exists())
        im.paste(Image.open(f).convert("RGB").resize((w, h), Image.LANCZOS), (x, y)); d.text((x, y - 46), t, fill=INK, font=font(21, True)); d.text((x + d.textlength(t, font=font(21, True)) + 12, y - 42), f"{place}, {nice(day, lang)}", fill=SUB, font=font(17))
        for v, yy in ((e["f1"], y), (e["f0"], y + h - 20)): s = f"{v:.0f}"; d.text((x - 8 - d.textlength(s, font=font(16)), yy), s, fill=SUB, font=font(16))
        d.text((x - 8 - d.textlength("МГц" if uk else "MHz", font=font(16)), y + h / 2 - 10), "МГц" if uk else "MHz", fill=SUB, font=font(16))
        d.text((x, y + h + 6), "0", fill=SUB, font=font(16)); s = f"{e['us']:.0f} {'мкс' if uk else 'µs'}"; d.text((x + w - d.textlength(s, font=font(16)), y + h + 6), s, fill=SUB, font=font(16))
        print(t, place, day, e["img"], e["info"])
    im.save(OUT / ("signals_uk.png" if uk else "signals.png"), optimize=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True); [(heatmap(x), signals(x)) for x in ("en", "uk")]
