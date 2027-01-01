"""Легкі знімки для сайту: PNG -> WebP (повний 800 px і малий 320 px для миттєвого показу).

    .venv\\Scripts\\python.exe -X utf8 analysis\\web_images.py      (після export_site.py)
Краї «поза знімком» одразу робимо прозорими, щоб браузер не перебирав мільйон пікселів на кожному кадрі.
В index.json поле image вказує на WebP, поле small на малу версію. PNG лишаються на диску як джерело й на сайт не йдуть.
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

IMAGES = Path(__file__).resolve().parent.parent / "web" / "public" / "data" / "images"
MIN_RUN, MIN_ROWS, MIN_AREA, QUALITY, SMALL = 6, 31, .01, 75, 320


def steady(v: np.ndarray) -> np.ndarray:
    """Лишає тільки край, що тримається щонайменше MIN_ROWS рядків: справжня межа знімка рівна, а темна вода дає рвані рядки."""
    win = lambda x: np.lib.stride_tricks.sliding_window_view(x, MIN_ROWS)
    v = np.pad(v.astype(int), MIN_ROWS - 1, mode="reflect", reflect_type="odd")   # край продовжуємо за кадр під тим самим кутом
    return win(win(v).min(1)).max(1)


def large(v: np.ndarray, least: float) -> np.ndarray:
    """Прибирає дрібні клаптики: справжній порожній край займає помітну частину кадру."""
    cut = np.flatnonzero(np.diff(np.r_[False, v > 0, False].astype(int)))
    for a, b in zip(cut[::2], cut[1::2]):
        if v[a:b].sum() < least: v[a:b] = 0
    return v


def mask(a: np.ndarray) -> np.ndarray:
    """True там, де дані є. Порожнє це нульові пікселі суцільним рядом від лівого чи правого краю."""
    on = a > 0
    lead = np.where(on.any(1), on.argmax(1), a.shape[1])
    trail = np.where(on.any(1), on[:, ::-1].argmax(1), 0)
    lead, trail = steady(lead), steady(trail)
    x = np.arange(a.shape[1])[None]
    lead, trail = (large(np.where(v >= MIN_RUN, v, 0), a.size * MIN_AREA) for v in (lead, trail))
    return (x >= lead[:, None]) & (x < a.shape[1] - trail[:, None])


def convert(png: str) -> tuple[int, int]:
    src = Path(png); full, small = src.with_suffix(".webp"), src.with_name(src.stem + "_s.webp")
    if not (full.exists() and small.exists() and min(full.stat().st_mtime, small.stat().st_mtime) >= src.stat().st_mtime):
        im = Image.open(src).convert("L"); m = mask(np.asarray(im)); out = im.convert("RGB")
        if not m.all():
            out.putalpha(Image.fromarray((m * 255).astype("uint8")))
        for path, pic, q in ((full, out, QUALITY), (small, out.resize((SMALL, SMALL), Image.LANCZOS), 60)):
            tmp = path.with_suffix(".tmp"); pic.save(tmp, "WEBP", quality=q, method=4, alpha_quality=80); tmp.replace(path)
    return full.stat().st_size, small.stat().st_size


def main() -> None:
    index, todo = {}, []
    for f in sorted(IMAGES.glob("*/index.json")):
        index[f] = json.loads(f.read_text(encoding="utf-8"))
        todo += [f.parent / (Path(i["image"]).stem + ".png") for i in index[f]["items"]]
    with ProcessPoolExecutor(3) as ex:
        size = list(ex.map(convert, map(str, todo), chunksize=8))
    for f, j in index.items():
        for i in j["items"]:
            s = Path(i["image"]).stem; i["image"], i["small"] = f"{s}.webp", f"{s}_s.webp"
        f.write_text(json.dumps(j, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"знімків {len(todo)}: PNG {sum(p.stat().st_size for p in todo) / 1e6:.0f} МБ -> WebP {sum(a for a, _ in size) / 1e6:.0f} МБ і малі {sum(b for _, b in size) / 1e6:.0f} МБ")


if __name__ == "__main__":
    main()
