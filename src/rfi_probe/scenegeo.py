"""Геометрія сцени за футпринтом: напрям проходу, позиція комірок сітки надлишку на землі (без tiff)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .config import project_root
from .geo import parse_ring

GRIDS = project_root() / "data" / "grids"
IMAGES = project_root() / "data" / "images"
HEAD = {"asc": np.array([-0.208, 0.978]), "desc": np.array([-0.208, -0.978])}  # (схід, північ), курс ≈348°/192°


def track_of(scene_name: str) -> str:
    """Трек = супутник + відносна орбіта (абсолютна орбіта mod 175): однакова геометрія зйомки кожні 12 днів."""
    return f"{scene_name[:3]}:{int(scene_name.split('_')[6]) % 175}"


def cell_id(lat, lon, cell: float):
    return np.floor(np.asarray(lat) / cell).astype(np.int64) * 100000 + np.floor(np.asarray(lon) / cell).astype(np.int64)


def load_scene(npz: Path):
    meta_p = IMAGES / npz.stem / "product.json"
    if not meta_p.is_file():
        return None
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    ring = parse_ring(meta.get("footprint", ""))
    if len(ring) < 4:
        return None
    z = np.load(npz)
    ex = z["excess"].astype(np.float32)
    start = str(meta.get("start", ""))
    direction = "desc" if int(start[11:13] or 0) < 9 else "asc"
    return {"id": npz.stem, "sat": npz.stem[:3], "dir": direction, "start": start, "ring": ring[:4],
            "ex": ex, "edges": z["edges"]}


def geolocate(sc):
    """lon/lat центрів комірок (n_az × n_rg) білінійно з чотирьох кутів футпринту. None, якщо геометрія незрозуміла."""
    ring = np.array(sc["ring"], float)  # (4, 2) lon, lat
    lon0, lat0 = ring[:, 0].mean(), ring[:, 1].mean()
    kx = 111.32 * np.cos(np.radians(lat0))
    xy = np.stack([(ring[:, 0] - lon0) * kx, (ring[:, 1] - lat0) * 111.32], 1)
    edges = [xy[(k + 1) % 4] - xy[k] for k in range(4)]
    lens = [np.hypot(*e) for e in edges]
    short = [0, 2] if lens[0] + lens[2] < lens[1] + lens[3] else [1, 3]
    a = edges[short[0]] - edges[short[1]]  # обидва ребра в напрямку обходу: протилежні, тому віднімаємо
    a = a / np.hypot(*a)
    if a @ HEAD[sc["dir"]] < 0:
        a = -a
    r = np.array([a[1], -a[0]])  # праворуч від курсу = далека дальність
    ar = np.stack([xy @ a, xy @ r], 1)
    corner = {}
    for k in range(4):
        corner[(ar[k, 0] > 0, ar[k, 1] > 0)] = k
    if len(corner) != 4:
        return None
    sn, sf, en, ef = (ring[corner[(False, False)]], ring[corner[(False, True)]],
                      ring[corner[(True, False)]], ring[corner[(True, True)]])
    n_az, n_rg = sc["ex"].shape
    u = ((np.arange(n_az) + 0.5) / n_az)[:, None]
    ed = sc["edges"]
    v = (((ed[:-1] + ed[1:]) / 2) / ed[-1])[None, :]
    lon = ((1 - u) * (1 - v) * sn[0] + (1 - u) * v * sf[0] + u * (1 - v) * en[0] + u * v * ef[0])
    lat = ((1 - u) * (1 - v) * sn[1] + (1 - u) * v * sf[1] + u * (1 - v) * en[1] + u * v * ef[1])
    return lon, lat
