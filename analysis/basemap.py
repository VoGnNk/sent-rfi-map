"""Власна карта сайту: готові WebP замість плиток із чужих серверів. Запускати лише тоді, коли додано місце або змінено стиль.

    .venv\\Scripts\\python.exe -X utf8 analysis\\basemap.py
Вхід:  векторні плитки OpenFreeMap (OpenMapTiles, дані OpenStreetMap) і висоти Mapzen Terrarium; кеш у data/basemap_cache.
Вихід: web/public/map/t/{z}/{x}_{y}.webp, квадрати 512x512 для масштабів 5-9 усюди й 10 біля наших місць: браузер бере лише видимі,
       тому карта чітка на кожному масштабі й легка. Темні аркуші та квадрати лишаються в кеші для glow.py.
Спірні лінії кордону не малюємо: Крим лишається частиною України.
"""
from __future__ import annotations

import gzip
import io
import json
import math
import struct
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
CACHE, OUT = ROOT / "data" / "basemap_cache", ROOT / "web" / "public" / "map"
DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
SS = 2   # малюємо вдвічі більшим і зменшуємо, щоб лінії були гладкі
LIGHT = dict(land=(236, 238, 233), sea=(203, 215, 220), near=(220, 229, 232), shore=(150, 168, 176), town=(217, 219, 214), road=(200, 203, 198), border=(112, 122, 127), shade=.55)
DARK = dict(land=(36, 42, 45), sea=(15, 20, 23), near=(24, 31, 35), shore=(84, 98, 105), town=(50, 57, 60), road=(50, 57, 60), border=(122, 134, 140), shade=.75)
SHEETS = {"overview": ((21.5, 42.3, 49.6, 57.5), 7, 1.0), "south": ((31.0, 43.2, 41.0, 48.4), 8, 1.3)}   # картинки для «Історії»: межі, масштаб даних, пікселів на піксель плитки
AREA, SOUTH = SHEETS["overview"][0], (32.0, 43.5, 41.0, 48.4)   # уся карта; де квадрати докладні (масштаб 10)
TILE, MARGIN, BLOCK = 512, 64, 4
SRC = {5: 7, 6: 7, 7: 7, 8: 8, 9: 8, 10: 10}   # масштаб квадратів: з якого масштабу даних малюємо
RELIEF = {5: 9, 6: 9, 7: 9, 8: 7, 9: 6, 10: 5}


def merc(lon: float, lat: float) -> tuple[float, float]:
    s = math.sin(math.radians(lat)); return (lon + 180) / 360, .5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def unmerc(x: float, y: float) -> tuple[float, float]:
    return x * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))


def get(url: str, name: str) -> bytes:
    f = CACHE / name
    if f.exists():
        return f.read_bytes()
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "basemap-builder"}), timeout=40) as r:
                b = r.read()
            break
        except Exception:   # noqa: BLE001
            if k == 4:
                raise
            time.sleep(2 * k + 1)
    f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b); return b


# ---------- читання векторної плитки (protobuf) ----------
def varint(b: bytes, i: int) -> tuple[int, int]:
    v = s = 0
    while True:
        c = b[i]; i += 1; v |= (c & 127) << s; s += 7
        if c < 128:
            return v, i


def fields(b: bytes):
    i = 0
    while i < len(b):
        k, i = varint(b, i); w = k & 7
        if w == 0: v, i = varint(b, i)
        elif w == 2: n, i = varint(b, i); v = b[i:i + n]; i += n
        elif w == 5: v = b[i:i + 4]; i += 4
        else: v = b[i:i + 8]; i += 8
        yield k >> 3, v


def packed(b: bytes) -> list[int]:
    out, i = [], 0
    while i < len(b):
        v, i = varint(b, i); out.append(v)
    return out


def value(b: bytes):
    for k, v in fields(b):
        return v.decode() if k == 1 else struct.unpack("<f", v)[0] if k == 2 else struct.unpack("<d", v)[0] if k == 3 else (v >> 1) ^ -(v & 1) if k == 6 else v


def geometry(g: list[int]) -> list[list[tuple[int, int]]]:
    parts, x, y, i, zz = [], 0, 0, 0, lambda v: (v >> 1) ^ -(v & 1)
    while i < len(g):
        c, n = g[i] & 7, g[i] >> 3; i += 1
        if c == 7:
            continue
        for _ in range(n):
            x += zz(g[i]); y += zz(g[i + 1]); i += 2
            if c == 1: parts.append([(x, y)])
            else: parts[-1].append((x, y))
    return parts


def tile(b: bytes, want: set[str]) -> dict[str, list]:
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    out = {}
    for k, layer in fields(b):
        if k != 3:
            continue
        name, ext, keys, vals, feats = "", 4096, [], [], []
        for k2, v in fields(layer):
            if k2 == 1: name = v.decode()
            elif k2 == 2: feats.append(v)
            elif k2 == 3: keys.append(v.decode())
            elif k2 == 4: vals.append(value(v))
            elif k2 == 5: ext = v
        if name not in want:
            continue
        for f in feats:
            d = dict(fields(f)); t = packed(d.get(2, b""))
            out.setdefault(name, []).append(({keys[t[i]]: vals[t[i + 1]] for i in range(0, len(t), 2)}, [[(x / ext, y / ext) for x, y in p] for p in geometry(packed(d.get(4, b"")))]))
    return out


LAYERS = {"water", "waterway", "landuse", "transportation", "boundary", "place"}


def area(p) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))


def draw(t: dict, n: int, detail: bool) -> dict[str, Image.Image]:
    """Маски однієї плитки розміром n: вода, забудова, дороги, річки, кордон."""
    m = {k: Image.new("L", (n, n)) for k in ("sea", "town", "road", "river", "border")}; d = {k: ImageDraw.Draw(v) for k, v in m.items()}
    px = lambda p: [(x * n, y * n) for x, y in p]
    for lay, key in (("water", "sea"), ("landuse", "town")):
        for a, g in t.get(lay, []):
            if lay == "landuse" and a.get("class") != "residential":
                continue
            for p in g:
                if len(p) > 2: d[key].polygon(px(p), fill=255 if area(p) > 0 else 0)
    for a, g in t.get("waterway", []):
        if a.get("class") in ("river", "canal"):
            for p in g: d["river"].line(px(p), fill=255, width=3 if n >= 1000 else 2)
    for a, g in t.get("transportation", []):
        c = a.get("class")
        if c in ("motorway", "trunk") or (detail and c in ("primary", "secondary", "rail")):
            for p in g: d["road"].line(px(p), fill=255, width=(5 if c in ("motorway", "trunk") else 3) if detail else 3 if n >= 1000 else 2)
    for a, g in t.get("boundary", []):
        if a.get("admin_level") == 2 and a.get("maritime") != 1 and a.get("disputed") != 1 and not a.get("claimed_by"):
            for p in g: d["border"].line(px(p), fill=255, width=4, joint="curve")
    return m


def relief(el: np.ndarray, metres: float, k: float) -> np.ndarray:
    """Тіні від світла з північного заходу, 0..1, рівнина дає 0,5."""
    gy, gx = np.gradient(el, metres)
    s = 1 / np.sqrt(1 + (gx * k) ** 2 + (gy * k) ** 2); light = (.5 * gx * k + .5 * gy * k + .707) * s   # світло під 45°
    return np.clip(.5 + (light - .707) * .9, 0, 1)


def mix(a: np.ndarray, color, m: np.ndarray, k: float = 1) -> np.ndarray:
    return a + (np.array(color, float) - a) * (m * k)[..., None]


def height(b: bytes) -> np.ndarray:
    q = np.asarray(Image.open(io.BytesIO(b)).convert("RGB"), float); return np.maximum(q[..., 0] * 256 + q[..., 1] + q[..., 2] / 256 - 32768, 0)


def files(z: int, c: int, r: int) -> tuple[bytes, bytes]:
    url = json.loads((CACHE / "planet.json").read_text())["tiles"][0]
    return get(url.format(z=z, x=c, y=r), f"v/{z}_{c}_{r}.pbf"), get(DEM.format(z=z, x=c, y=r), f"d/{z}_{c}_{r}.png")


def span(b: tuple, z: int) -> tuple[int, int, int, int]:
    """Плитки масштабу z, які накривають межі: перший і останній стовпець та рядок."""
    p, q = merc(b[0], b[3]), merc(b[2], b[1]); N = 2 ** z; return int(p[0] * N), int(p[1] * N), int(q[0] * N), int(q[1] * N)


def scene(z: int, n: int, box: tuple, detail: bool, limit: tuple) -> tuple[dict, np.ndarray, dict]:
    """Маски й висоти прямокутника box (у пікселях світу, де плитка даних масштабу z має n пікселів) плюс прочитані плитки."""
    w, h = box[2] - box[0], box[3] - box[1]; big = n * SS
    M = {k: Image.new("L", (w * SS, h * SS)) for k in ("sea", "town", "road", "river", "border")}; got = {}
    c0, r0, c1, r1 = [math.floor(v / n) for v in (box[0], box[1], box[2] - 1, box[3] - 1)]; E = np.zeros(((r1 - r0 + 3) * 256, (c1 - c0 + 3) * 256), "float32")
    for c in range(c0 - 1, c1 + 2):
        for r in range(r0 - 1, r1 + 2):
            if not (limit[0] <= c <= limit[2] and limit[1] <= r <= limit[3]): continue
            inside = c0 <= c <= c1 and r0 <= r <= r1
            if not inside and not (CACHE / f"d/{z}_{c}_{r}.png").exists(): continue
            v, e = files(z, c, r); E[(r - r0 + 1) * 256:(r - r0 + 2) * 256, (c - c0 + 1) * 256:(c - c0 + 2) * 256] = height(e)
            if not inside: continue
            got[c, r] = t = tile(v, LAYERS)
            for k, im in draw(t, big, detail).items(): M[k].paste(im, ((c * n - box[0]) * SS, (r * n - box[1]) * SS))
    M = {k: np.asarray(v.resize((w, h), Image.BOX), float) / 255 for k, v in M.items()}
    q = 256 / n; ox, oy = (c0 - 1) * n, (r0 - 1) * n; crop = tuple(v * q for v in (box[0] - ox, box[1] - oy, box[2] - ox, box[3] - oy))
    im = Image.fromarray(E)
    el = im.resize((w, h), Image.BICUBIC, box=crop)
    if n > 300: el = Image.fromarray(smooth(np.asarray(el), n / 256 * .8).astype("float32"))   # розтягнуті висоти інакше лишають сітку
    return M, np.asarray(el, float), got


def smooth(a: np.ndarray, sigma: float) -> np.ndarray:
    k = np.arange(-math.ceil(3 * sigma), math.ceil(3 * sigma) + 1); g = np.exp(-.5 * (k / sigma) ** 2); g /= g.sum(); p = len(k) // 2
    for ax in (0, 1):
        b = np.pad(a, [(p, p) if i == ax else (0, 0) for i in (0, 1)], mode="edge").astype("float32"); out = np.zeros_like(a, "float32")
        for i, w in enumerate(g): out += w * (b[i:i + a.shape[0]] if ax == 0 else b[:, i:i + a.shape[1]])
        a = out
    return a


def compose(M: dict, el: np.ndarray, metres: float, k: float, style: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Готова картинка, вода й лінії (берег і кордон)."""
    C = LIGHT if style == "light" else DARK; hill, sea = relief(el, metres, k), M["sea"]
    soft = lambda r: np.asarray(Image.fromarray(((1 - sea) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(r)), float) / 255
    near = np.clip(soft(5) * .9 + soft(16) * .8, 0, 1); fine = 1 - soft(.9); edge = np.clip(4 * fine * (1 - fine), 0, 1) ** 1.6; sea = 1 - soft(.45)   # берег суцільний: без розмиття лінія тонша за піксель і рветься
    flat = lambda c: np.broadcast_to(np.array(c, float), (*sea.shape, 3)).copy()
    land = mix(flat(C["land"]), C["town"], M["town"], .8)
    land = land * (1 + (hill - .5) * C["shade"] * (1 if style == "light" else 2.2))[..., None]
    land = mix(land, C["road"], M["road"], .9); land = mix(land, C["sea"] if style == "light" else C["shore"], M["river"], 1 if style == "light" else .35)
    im = land * (1 - sea[..., None]) + mix(flat(C["sea"]), C["near"], near) * sea[..., None]
    im = mix(mix(im, C["shore"], edge, .9), C["border"], M["border"], .9)
    return np.clip(im, 0, 255).astype("uint8"), (sea * 255).astype("uint8"), (np.maximum(edge, M["border"]) * 255).astype("uint8")


def ground(z: int, n: int, y0: float, y1: float) -> float:
    return 40075016 * math.cos(math.radians((y0 + y1) / 2)) / (2 ** z * n)


def sheet(job: tuple) -> dict:
    """Темний аркуш цілком (для «Історії») або лише підписи місця."""
    name, b, z, scale, paint = job; x0, y0, x1, y1 = b; N = 2 ** z; lim = span(b, z); labels = {}; size = None
    if paint:
        n = round(256 * scale); p, q = merc(x0, y1), merc(x1, y0); box = tuple(round(v * N * n) for v in (*p, *q))
        M, el, got = scene(z, n, box, False, lim); im, sea, line = compose(M, el, ground(z, n, y0, y1), 9 if z == 7 else 5, "dark"); size = im.shape[1::-1]
        np.savez_compressed(CACHE / f"{name}_dark.npz", im=im, sea=sea, line=line)
    else:
        got = {(c, r): tile(files(z, c, r)[0], {"place"}) for c in range(lim[0], lim[2] + 1) for r in range(lim[1], lim[3] + 1)}
    for (c, r), t in got.items():
        for p, g in t.get("place", []):
            if p.get("class") in ("city", "town", "village") and 0 <= g[0][0][0] < 1 and 0 <= g[0][0][1] < 1:
                lon, lat = unmerc((c + g[0][0][0]) / N, (r + g[0][0][1]) / N)
                if x0 < lon < x1 and y0 < lat < y1:
                    labels[p.get("name:uk") or p.get("name")] = dict(uk=p.get("name:uk") or p.get("name"), en=p.get("name:en") or p.get("name:latin") or p.get("name"), lat=round(lat, 3), lon=round(lon, 3), c=p["class"], r=p.get("rank") or 99)
    return dict(name=name, bounds=[[y0, x0], [y1, x1]], size=size, labels=sorted(labels.values(), key=lambda q: q["r"]))


def block(job: tuple) -> int:
    """Кілька сусідніх квадратів за раз: розмиття берега не лишає швів, бо малюємо із запасом."""
    T, c0, r0, c1, r1, styles = job; z = SRC[T]; n = TILE // 2 ** (z - T) if z >= T else TILE * 2 ** (T - z)
    box = (c0 * TILE - MARGIN, r0 * TILE - MARGIN, (c1 + 1) * TILE + MARGIN, (r1 + 1) * TILE + MARGIN); W = 2 ** T * TILE
    y0, y1 = unmerc(.5, box[3] / W)[1], unmerc(.5, box[1] / W)[1]; M, el, _ = scene(z, n, box, T == 10, (0, 0, 2 ** z, 2 ** z) if T == 10 else span(AREA, z)); total = 0
    for s in styles:
        im, sea, line = compose(M, el, ground(T, TILE, y0, y1), RELIEF[T], s); cut = lambda a: a[MARGIN:-MARGIN, MARGIN:-MARGIN]
        if s == "dark":
            f = CACHE / f"dark/{T}_{c0}_{r0}.npz"; f.parent.mkdir(exist_ok=True); np.savez_compressed(f, im=cut(im), sea=cut(sea), line=cut(line)); continue
        im = cut(im)
        for c in range(c0, c1 + 1):
            for r in range(r0, r1 + 1):
                f = OUT / f"t/{T}/{c}_{r}.webp"; f.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(im[(r - r0) * TILE:(r - r0 + 1) * TILE, (c - c0) * TILE:(c - c0 + 1) * TILE]).save(f, "WEBP", quality=74, method=5); total += f.stat().st_size
    return total


def blocks(T: int, b: tuple, styles: tuple) -> list[tuple]:
    c0, r0, c1, r1 = span(b, T); return [(T, c, r, min(c + BLOCK - 1, c1), min(r + BLOCK - 1, r1), styles) for c in range(c0, c1 + 1, BLOCK) for r in range(r0, r1 + 1, BLOCK)]


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True); get("https://tiles.openfreemap.org/planet", "planet.json")
    P = json.loads((ROOT / "web/public/data/scenes.json").read_text(encoding="utf-8"))["points"]
    near = {}
    for p in P:
        h = .30; w = .44 / math.cos(math.radians(p["lat"])); near[p["id"]] = (round(p["lon"] - w, 4), round(p["lat"] - h, 4), round(p["lon"] + w, 4), round(p["lat"] + h, 4))   # близько 98 на 67 км
    deep = [SOUTH] + [b for b in near.values() if not (SOUTH[0] <= b[0] and b[2] <= SOUTH[2] and SOUTH[1] <= b[1] and b[3] <= SOUTH[3])]
    need = {(z, c, r) for z, bs in ((7, [AREA]), (8, [AREA]), (10, deep + list(near.values()))) for b in bs for q in [span(b, z)] for c in range(q[0], q[2] + 1) for r in range(q[1], q[3] + 1)}
    miss = [q for q in need if not (CACHE / "d/{}_{}_{}.png".format(*q)).exists() or not (CACHE / "v/{}_{}_{}.pbf".format(*q)).exists()]; print("докачати плиток даних:", len(miss), "з", len(need), flush=True)
    with ThreadPoolExecutor(6) as ex:
        for i, _ in enumerate(ex.map(lambda q: files(*q), miss), 1):
            if i % 100 == 0: print("  є", i, flush=True)
    jobs = [(k, b, z, s, True) for k, (b, z, s) in SHEETS.items()] + [(k, b, 10, 1, False) for k, b in near.items()]
    J = [q for T in range(5, 10) for q in blocks(T, AREA, ("light", "dark") if T < 9 else ("light",))] + list({q[:5]: q for b in deep for q in blocks(10, b, ("light",))}.values())
    with ProcessPoolExecutor(3) as ex:
        R = list(ex.map(sheet, jobs)); print("аркуші готові, блоків", len(J), flush=True); done = 0
        for i, k in enumerate(ex.map(block, J), 1):
            done += k
            if i % 20 == 0: print(f"  {i}/{len(J)}, {done // 1024 // 1024} МБ", flush=True)
    for r in R:
        print(r["name"], "підписів", len(r["labels"]), [q["uk"] for q in r["labels"][:6]])
    (CACHE / "sheets.json").write_text(json.dumps(R, ensure_ascii=False), encoding="utf-8")
    def edges(b):   # межі докладних квадратів, трохи всередину, щоб карта не просила сусідніх
        q, N, e = span(b, 10), 1024, 1e-4; (w, n), (o, s) = unmerc(q[0] / N, q[1] / N), unmerc((q[2] + 1) / N, (q[3] + 1) / N); return [[round(s + e, 4), round(w + e, 4)], [round(n - e, 4), round(o - e, 4)]]
    (CACHE / "deep.json").write_text(json.dumps([edges(b) for b in deep]), encoding="utf-8")
    F = list(OUT.glob("t/*/*.webp")); print("квадратів", len(F), "разом", sum(p.stat().st_size for p in F) // 1024, "КБ")


if __name__ == "__main__":
    main()
