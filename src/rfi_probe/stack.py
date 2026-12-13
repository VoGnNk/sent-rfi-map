"""Детектор по стеку знімків: піксель порівнюється з тим, яким він БУВАЄ на цьому місці при тій самій геометрії зйомки.

Чому так. Завада додає потужність у цілі смуги знімка, але над сушею цей приріст тонув у яскравості поверхні, а над
морем детектор «по блоках проти сусідніх рядків» не бачив широких смуг (вони піднімають і свій «спокійний» рівень).
Тому для вікна точки беремо всі знімки одного треку (однаковий напрям проходу і позиція точки в смузі), вирівняні на
північ угорі, і для кожного пікселя знаходимо його звичайний рівень: 20-й перцентиль у часі (дБ). Перевищення = знімок
мінус цей рівень, згладжене великим вікном, щоб прибрати спекл.

Обмеження: те, що на цьому місці майже завжди (постійне джерело), у звичайний рівень потрапляє і не видно.
"""
from __future__ import annotations

import glob
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import imagery
from .config import data_dir, project_root
from .locations import Location

HALF_KM = 20.0
REF_PCT = 2.0         # «звичайний» (чистий) рівень: низький перцентиль у часі; 20-й був забруднений завадами
MIN_REF = 6           # мінімум знімків у піксельному стеку
MIN_GROUP = 6         # менше знімків у треку: детектор не застосовуємо
SMOOTH = 15           # згладжування різниці, пікселів (≈750 м)
GATE_PCT = 60.0       # смуга справжня, якщо піднята щонайменше у ~40% пікселів свого рядка (плями моря/суші не проходять)
GATE_ROWS = 32        # групи рядків вихідного знімка для перевірки смуг
ALPHA_LO, ALPHA_HI = 6.5, 14.0  # прозоро до ALPHA_LO дБ, майже суцільно від ALPHA_HI (природні зміни стану моря до ~3 дБ)
COL_BIN = 1500         # позиції точки в смузі в межах цього кроку вважаємо одним треком


def windows_dir(loc: Location) -> Path:
    return data_dir() / "windows" / loc.id


def build_windows(loc: Location, log=print) -> int:
    """Вирізає вікно точки з кожного скачаного tiff і кешує його. Існуючі пропускає."""
    out = windows_dir(loc)
    out.mkdir(parents=True, exist_ok=True)
    made = 0
    for d in sorted(glob.glob(str(data_dir() / "images" / "*.SAFE"))):
        tifs = [t for t in glob.glob(d + "\\*.tiff")] + [t for t in glob.glob(d + "/*.tiff")]
        name = Path(d).name
        dest = out / f"{name}.npz"
        if not tifs or dest.exists():
            continue
        try:
            arr = imagery.open_array(tifs[0])
            gm = imagery.read_geomap(tifs[0])
            w = imagery.northup_window(arr, gm, loc.lat, loc.lon, HALF_KM, min_inside=0.1)
        except Exception as exc:
            log(f"  {name[:40]}: помилка {type(exc).__name__}: {exc}")
            continue
        if w is None:
            continue
        np.savez_compressed(dest, db=w.db.astype(np.float16), row=w.row_idx.astype(np.int32), col=w.col_idx.astype(np.int32),
                            bounds=np.array(w.bounds), coverage=w.coverage, shape=np.array(arr.shape))
        made += 1
        log(f"  вікно {name[:48]} покриття {w.coverage:.2f}")
    return made


def _signature(name: str, z) -> tuple[str, int] | None:
    """(напрям проходу, позиція точки в смузі): однакові значення = той самий трек."""
    h, wd = int(z["shape"][0]), int(z["shape"][1])
    c = int(z["col"][z["col"].shape[0] // 2, z["col"].shape[1] // 2])
    if c <= 0 or c >= wd - 1:
        return None  # центр вікна поза сценою: трек невідомий
    start_hour = int(name.split("_")[4][9:11])
    return ("desc" if start_hour < 9 else "asc", round(c / COL_BIN))


def _boxmean_nan(a: np.ndarray, k: int) -> np.ndarray:
    """Ковзне середнє k×k, що ігнорує NaN; там, де валідних пікселів у вікні мало, повертає NaN."""
    m = np.isfinite(a).astype(np.float64)
    v = np.where(np.isfinite(a), a, 0.0).astype(np.float64)
    pad = k // 2

    def box(x):
        c = np.pad(x, ((pad + 1, pad), (pad + 1, pad)), mode="constant").cumsum(0).cumsum(1)
        return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]

    s, n = box(v), box(m)
    return np.where(n >= 0.3 * k * k, s / np.maximum(n, 1), np.nan)


def compute_excess(group: list[np.ndarray], with_ref: bool = False):
    """Для стеку вікон одного треку повертає згладжене перевищення (дБ) для кожного вікна (і еталонний рівень, якщо треба)."""
    st = np.stack(group).astype(np.float32)
    valid = np.isfinite(st).sum(axis=0)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            ref = np.nanpercentile(st, REF_PCT, axis=0)
    ref = np.where(valid >= MIN_REF, ref, np.nan)
    out = []
    for w in st:
        e = np.clip(w - ref, -5.0, 40.0)
        out.append(_boxmean_nan(e, SMOOTH).astype(np.float32))
    return (out, ref) if with_ref else out


def _otsu(x: np.ndarray, bins: int = 64) -> float:
    h, edges = np.histogram(x, bins=bins)
    c = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(h)
    w1 = w0[-1] - w0
    m0 = np.cumsum(h * c) / np.maximum(w0, 1)
    m1 = (np.sum(h * c) - np.cumsum(h * c)) / np.maximum(w1, 1)
    return float(c[np.argmax(w0 * w1 * (m0 - m1) ** 2)])


def second_pass(e: np.ndarray, ref_db: np.ndarray, rows: np.ndarray):
    """Другий прохід: з кандидатів (перший прохід) лишаємо лише смуги завад.
    1) Поділ на море (темний еталон) і сушу (яскравий) за Оцу.
    2) Для кожного класу забираємо рівень, спільний для всього знімка у «чистих» рядках (20-й перцентиль по рядках):
       це вітер/хвилювання для моря і вегетація/вологість для суші. Стеля зсуву: 3 дБ море, 2 дБ суша.
    3) Лишаємо перевищення не вище за рівень свого рядка (найбільша з медіан по класах): смуга піднімає цілі рядки,
       а окрема пляма (поле, лід на озері) піднімає лише себе. Рівень рядка інтерполюється між групами рядків."""
    ok = np.isfinite(e) & np.isfinite(ref_db)
    if ok.sum() < 1000:
        return e, np.zeros(e.shape, bool)
    thr = _otsu(ref_db[ok])
    sea = ok & (ref_db < thr)
    land = ok & ~(ref_db < thr)
    grp = (rows // GATE_ROWS).astype(np.int64)
    gid = np.unique(grp[ok])
    med = {}
    for name, mask, cap in (("sea", sea, 3.0), ("land", land, 2.0)):
        vals, cen = [], []
        for g in gid:
            m = mask & (grp == g)
            if m.sum() >= 150:
                vals.append(float(np.median(e[m])))
                cen.append(float(rows[m].mean()))
        med[name] = (np.array(cen), np.array(vals), cap)
    e1 = e.copy()
    for name, mask in (("sea", sea), ("land", land)):
        cen, vals, cap = med[name]
        if len(vals) >= 8:
            off = float(np.clip(np.percentile(vals, 20), 0, cap))
            e1[mask] = e[mask] - off
            med[name] = (cen, vals - off, cap)
    # рівень рядка: максимум з інтерпольованих медіан по класах
    lvl = np.full(e.shape, -np.inf)
    for name in ("sea", "land"):
        cen, vals, _ = med[name]
        if len(vals) >= 3:
            lvl = np.maximum(lvl, np.interp(rows.astype(np.float64), cen, vals))
    lvl = np.where(np.isfinite(lvl), np.maximum(lvl, 0.0), 0.0)
    return np.where(ok, np.minimum(e1, lvl), np.nan), sea


def _overlay_png(e: np.ndarray, db: np.ndarray, path: Path, cand: np.ndarray | None = None,
                 sea: np.ndarray | None = None, lo: float | None = None, hi: float | None = None) -> None:
    """RGBA-шар. Червоний: завада (пройшла другий прохід). Синій: кандидат над морем, відкинутий (хвилювання, вітер).
    Зелений: кандидат над сушею, відкинутий (поля, вегетація, лід). Прозорість росте з величиною перевищення."""
    lo = ALPHA_LO if lo is None else lo
    hi = ALPHA_HI if hi is None else hi
    ok = np.isfinite(e) & np.isfinite(db)
    a_red = np.where(ok, np.clip((e - lo) / (hi - lo), 0, 1), 0)
    rgba = np.zeros(e.shape + (4,), np.uint8)
    rgba[..., 0] = 255
    rgba[..., 1] = 40
    rgba[..., 2] = 40
    rgba[..., 3] = (a_red * 200).astype(np.uint8)
    if cand is not None and sea is not None:
        rem = np.where(ok, np.maximum(cand - np.nan_to_num(e, nan=0.0), 0.0), 0.0)
        a_rem = np.clip((rem - lo) / (hi - lo), 0, 1) * 170
        use = (a_rem > rgba[..., 3]) & (a_red < 0.25)
        for mask, col in ((use & sea, (30, 110, 255)), (use & ~sea, (40, 170, 60))):
            rgba[mask, 0], rgba[mask, 1], rgba[mask, 2] = col
            rgba[mask, 3] = a_rem[mask].astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")
    for attempt in range(5):  # Windows іноді тимчасово блокує запис (антивірус, індексатор): повторюємо
        try:
            img.save(path)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(1.5)


def _metrics(e: np.ndarray, db: np.ndarray) -> dict:
    ok = np.isfinite(e) & np.isfinite(db)
    if not ok.any():
        return {"cells_valid": 0, "mean_excess": None, "max_excess": None, "frac3": None, "frac6": None}
    v = e[ok]
    return {"cells_valid": int(v.size), "mean_excess": round(float(np.clip(v, 0, None).mean()), 4),
            "max_excess": round(float(v.max()), 4), "frac3": round(float((v > 3).mean()), 4),
            "frac6": round(float((v > 6).mean()), 4)}


def _write_retry(path: Path, text: str) -> None:
    """Запис тексту з повторами: Windows іноді тимчасово блокує файл (OSError 22)."""
    for attempt in range(6):
        try:
            path.write_text(text, encoding="utf-8")
            return
        except OSError:
            if attempt == 5:
                raise
            time.sleep(1.5)


def detect(loc: Location, log=print) -> int:
    """Перераховує червоний шар і метрики вікна для всіх знімків точки за стеком; оновлює кеш і index.json."""
    from .pipeline import write_index

    wins = {}
    for f in sorted(glob.glob(str(windows_dir(loc) / "*.npz"))):
        z = np.load(f)
        name = Path(f).stem
        wins[name] = (z, _signature(name, z))
    groups: dict[tuple, list[str]] = {}
    for name, (_, sig) in wins.items():
        if sig is not None:
            groups.setdefault(sig, []).append(name)
    log(f"Вікон: {len(wins)}; треків: {len(groups)} (знімків: " + ", ".join(f"{k[0]}/{k[1]}:{len(v)}" for k, v in sorted(groups.items())) + ")")

    root = project_root() / "web" / "public" / "data" / "images" / loc.id
    caches = {}
    for p in root.glob("*.json"):
        if p.name != "index.json":
            it = json.loads(p.read_text(encoding="utf-8")).get("item")
            if it:
                caches[it["id"]] = p
    done = 0
    for sig, names in groups.items():
        if len(names) < MIN_GROUP:
            log(f"  трек {sig}: лише {len(names)} знімків, пропускаю")
            continue
        dbs = [wins[n][0]["db"].astype(np.float32) for n in names]
        excess, ref = compute_excess(dbs, with_ref=True)
        for n, db, cand in zip(names, dbs, excess):
            e, sea = second_pass(cand, ref, wins[n][0]["row"])
            cache = caches.get(n)
            if cache is None:
                continue
            c = json.loads(cache.read_text(encoding="utf-8"))
            item = c["item"]
            _overlay_png(e, db, root / item["overlay"], cand, sea)
            item.setdefault("window_old", item["window"])
            item["window"] = _metrics(e, db)
            item["detector"] = "stack"
            for k in ("clean", "overlay_clean", "slc"):
                item.pop(k, None)
            (root / item["overlay"].replace("_band.png", "_clean.png")).unlink(missing_ok=True)
            _write_retry(cache, json.dumps(c, ensure_ascii=False))
            done += 1
    write_index(loc, HALF_KM)
    log(f"Перераховано знімків: {done}")
    return done
