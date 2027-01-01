"""Карта завад: темна карта зі світінням і лініями рівня 5, 10 і 20% (як ізобари на карті погоди), усе в одній картинці.

    .venv\\Scripts\\python.exe -X utf8 analysis\\glow.py      (після export_regions.py і basemap.py)
Вхід:  web/public/data/regions.json, data/basemap_cache/sheets.json
Вихід: web/public/map/h/{z}/{x}_{y}.webp (сторінка «Карта»), overview_heat.webp і south_heat.webp («Історія»), web/src/mapdata.json (межі, лінії рівня, підписи)
Згладжування не додає точності: клітинка й так означає «супутник дивився сюди», а це смуга близько 80 км.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from basemap import CACHE, OUT, ROOT, TILE, merc, unmerc

SIGMA = (.17, .25)   # згладжування в градусах широти й довготи
LEVELS = (.05, .10, .20)
STOPS = [(0, (70, 34, 0), 0), (.012, (92, 44, 0), 0), (.03, (122, 58, 0), .42), (.06, (176, 84, 0), .62), (.10, (226, 120, 8), .76), (.20, (255, 176, 46), .88), (.30, (255, 226, 150), .95), (.45, (255, 246, 222), .98)]
CITIES = """Київ Харків Дніпро Одеса Запоріжжя Миколаїв Херсон Донецьк Маріуполь Луганськ Сімферополь Севастополь Керч Краснодар Ростов-на-Дону Новоросійськ Сочі Волгоград
Саратов Воронеж Курськ Бєлґород Москва Тула Мінськ Полтава Суми Ставрополь Тамбов Липецьк Брянськ Пенза Чернігів Вінниця Житомир Кишинів Гомель Орел Смоленськ Рязань Черкаси Мелітополь Бердянськ Таганрог""".split()
FIX = {"Бєлґород": "Бєлгород"}


def field(r: dict, lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Гаусове середнє клітинок на сітці lat x lon і вага (скільки даних поруч)."""
    c = np.array(r["cells"], float); y, x = c[:, 0] + r["dlat"] / 2, c[:, 1] + r["dlon"] / 2
    a = np.exp(-.5 * ((lat[:, None] - y) / SIGMA[0]) ** 2); b = np.exp(-.5 * ((lon[:, None] - x) / SIGMA[1]) ** 2)
    w = a @ b.T; v = (a * c[:, 2]) @ b.T
    return v / np.maximum(w, 1e-9), w


def contours(z: np.ndarray, level: float) -> list[np.ndarray]:
    """Марширувальні квадрати: замкнені й відкриті лінії в координатах сітки (рядок, стовпець)."""
    seg = {}; H, W = z.shape; up = z >= level
    mix = up[:-1, :-1].astype(int) + up[:-1, 1:] * 2 + up[1:, 1:] * 4 + up[1:, :-1] * 8
    P = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 5: [(3, 0), (1, 2)], 6: [(0, 2)], 7: [(3, 2)], 8: [(2, 3)], 9: [(2, 0)], 10: [(0, 1), (2, 3)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)]}
    edge = lambda i, j, e: ("h", i, j) if e == 0 else ("v", i, j + 1) if e == 1 else ("h", i + 1, j) if e == 2 else ("v", i, j)
    for i, j in zip(*np.nonzero((mix > 0) & (mix < 15))):
        for a, b in P[int(mix[i, j])]:
            p, q = edge(i, j, a), edge(i, j, b); seg.setdefault(p, []).append(q); seg.setdefault(q, []).append(p)
    def xy(e):
        k, i, j = e; a, b = z[i, j], z[i, j + 1] if k == "h" else z[i + 1, j]; t = (level - a) / (b - a)
        return (i, j + t) if k == "h" else (i + t, j)
    out = []
    while seg:
        s = next((e for e, n in seg.items() if len(n) == 1), None) or next(iter(seg)); line = [s]; cur = s
        while seg.get(cur):
            nxt = seg[cur].pop(); seg[nxt].remove(cur)
            if not seg[cur]: del seg[cur]
            cur = nxt; line.append(cur)
        seg.pop(cur, None); out.append(np.array([xy(e) for e in line]))
    return out


def town(q: dict) -> dict:
    return dict(uk=FIX.get(q["uk"], re.sub(r" \(.*", "", q["uk"])), en=q["en"].replace("’", "").replace("ʹ", ""), lat=q["lat"], lon=q["lon"])


def paint(q, world: tuple, r: dict) -> tuple[np.ndarray, float]:
    """Кладе світіння на темну карту. Берег і кордон лишаються видимі, де прольотів замало, карта темніша. world: лівий, верхній, правий, нижній край у частках світу."""
    im, sea, line = q["im"].astype(float), q["sea"] / 255, q["line"] / 255; H, W = sea.shape; (x0, y0, x1, y1) = world
    lon = np.array([unmerc(x0 + (x1 - x0) * (i + .5) / W, .3)[0] for i in range(W)]); lat = np.array([unmerc(.5, y0 + (y1 - y0) * (i + .5) / H)[1] for i in range(H)])
    z, wt = field(r, lat, lon); seen = np.clip((wt - .25) / .5, 0, 1); top = float(z[seen > .5].max(initial=0)); v = [s[0] for s in STOPS]
    c, a = np.dstack([np.interp(z, v, [s[1][i] for s in STOPS]) for i in range(3)]), np.interp(z, v, [s[2] for s in STOPS]) * seen
    rel = im.mean(2) / 41; c = c * np.where(sea > .5, .86, np.clip(.72 + .28 * rel, .5, 1.15))[..., None]   # рельєф видно і крізь світіння
    out = im * (1 - .45 * (1 - seen))[..., None] * (1 - a[..., None]) + c * a[..., None]
    out += (np.array([30, 14, 2.]) - out) * (line * np.clip((a - .35) * 1.6, 0, .75))[..., None]
    return np.clip(out, 0, 255).astype("uint8"), top


def sheet(name: str, b: list, r: dict) -> float:
    im, top = paint(np.load(CACHE / f"{name}_dark.npz"), (*merc(b[0][1], b[1][0]), *merc(b[1][1], b[0][0])), r)
    Image.fromarray(im).save(OUT / f"{name}_heat.webp", "WEBP", quality=62, method=6); return top


def tiles(f: Path) -> int:
    """Ті самі квадрати, що й у світлої карти, масштаби 5-8: далі наближати нема чого, смуга й так широка."""
    r = json.loads((ROOT / "web/public/data/regions.json").read_text(encoding="utf-8")); T, c0, r0 = map(int, f.stem.split("_")); q = {k: v for k, v in np.load(f).items()}; h, w = q["sea"].shape; S = 2 ** T; total = 0
    im, _ = paint(q, (c0 / S, r0 / S, c0 / S + w / TILE / S, r0 / S + h / TILE / S), r)
    for i in range(h // TILE):
        for j in range(w // TILE):
            o = OUT / f"h/{T}/{c0 + j}_{r0 + i}.webp"; o.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(im[i * TILE:(i + 1) * TILE, j * TILE:(j + 1) * TILE]).save(o, "WEBP", quality=58, method=5); total += o.stat().st_size
    return total


def main() -> None:
    r = json.loads((ROOT / "web/public/data/regions.json").read_text(encoding="utf-8")); S = {s["name"]: s for s in json.loads((CACHE / "sheets.json").read_text(encoding="utf-8"))}
    top = [sheet(n, S[n]["bounds"], r) for n in ("overview", "south")]
    with ProcessPoolExecutor(3) as ex: kb = sum(ex.map(tiles, sorted((CACHE / "dark").glob("*.npz")))) // 1024
    glat, glon = np.arange(42.5, 57.45, .06), np.arange(30.8, 49.5, .08); g, gw = field(r, glat, glon); lines = []
    for lv in LEVELS:
        for p in contours(np.where(gw > 1e-3, g, 0), lv):
            ok = np.array([gw[int(round(i)), int(round(j))] > .9 for i, j in p])   # краєм даних лінію не ведемо
            for part in np.split(np.arange(len(p)), np.nonzero(np.diff(ok.astype(int)))[0] + 1):
                if not ok[part[0]] or len(part) < 14: continue
                e = p[part]; q = np.column_stack([np.interp(e[:, 0], range(len(glat)), glat), np.interp(e[:, 1], range(len(glon)), glon)])
                lines.append(dict(v=round(lv * 100), p=[[round(float(a), 2), round(float(b), 2)] for a, b in q]))
    have = {q["uk"]: q for q in S["overview"]["labels"]}; cities = [town(have[c]) for c in CITIES if c in have]; print("немає підпису:", [c for c in CITIES if c not in have])
    near = {}
    for k, s in S.items():
        if k in ("overview", "south"): continue
        keep = []
        for q in s["labels"]:
            if not re.search("[ыэъё]", q["uk"] + "") and re.fullmatch(r"[A-Za-zʹ’'\- ]+", q["en"] or "") and all(abs(q["lat"] - o["lat"]) > .055 or abs(q["lon"] - o["lon"]) > .17 for o in keep): keep.append(town(q))
        near[k] = keep[:9]
    points = [dict(id=p["id"], name=p["name"], lat=p["lat"], lon=p["lon"]) for p in json.loads((ROOT / "web/public/data/scenes.json").read_text(encoding="utf-8"))["points"]]
    data = dict(points=points, sheets={k: S[k]["bounds"] for k in ("overview", "south")}, deep=json.loads((CACHE / "deep.json").read_text()), lines=lines, cities=cities, near=near)
    f = ROOT / "web/src/mapdata.json"; f.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("найбільше після згладжування", [round(t, 3) for t in top], "ліній", len(lines), "темних квадратів, КБ:", kb, [f"{p.name} {p.stat().st_size // 1024} КБ" for p in OUT.glob("*_heat.webp")], "mapdata", f.stat().st_size // 1024, "КБ"); print(near["sevastopol"], near["kerch_bridge"])


if __name__ == "__main__":
    main()
