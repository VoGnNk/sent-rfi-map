"""Конвеєр для багатьох точок: план сцен -> завантаження (кілька потоків) -> аналіз -> компактні дані -> видалення tiff.

Відновлюваність: повторний запуск пропускає все, що вже пораховано (кеш по кожній парі точка+сцена).
Що лишається після обробки сцени (tiff, ≈1 ГБ, видаляється):
  data/images/<сцена>/product.json   метадані (контур, дата, розмір)
  data/raw/<сцена>/*.xml             вбудований звіт ESA про завади
  data/grids/<сцена>.npz             таблиця «шумове дно» по всій сцені (можна перерахувати метрики без tiff)
  web/public/data/images/<точка>/    PNG-вирізки, шар перевищення, метрики
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from . import catalogue, imagery, rfi_parser
from .auth import TokenProvider
from .catalogue import Product
from .config import credentials, data_dir, project_root
from .download import fetch_measurement, fetch_rfi_annotation
from .http import new_session
from .locations import Location

DEFAULT_GB = 0.85  # орієнтовний розмір однієї сцени, поки реальних даних немає


def out_root() -> Path:
    return project_root() / "web" / "public" / "data" / "images"


def stamp_of(start: str, name: str) -> str:
    return start[:19].replace(":", "").replace("-", "") or name[17:32]


def base_of(start: str, name: str) -> str:
    return f"{stamp_of(start, name)}_{name[:3]}"


def _tiffs(prod_dir: Path) -> list[Path]:
    return [t for t in sorted(prod_dir.glob("*.tif*")) if t.suffix in (".tif", ".tiff")]  # без .part


def esa_summary(prod_name: str) -> dict | None:
    d = data_dir() / "raw" / prod_name
    if not d.is_dir():
        return None
    for x in sorted(d.glob("rfi-*-vv-*.xml")):
        try:
            r = rfi_parser.parse_rfi_file(x).to_dict()
        except Exception:
            return None
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}
    return None


def cache_state(loc: Location, base: str, half_km: float) -> str:
    """'ok' (є результат), 'outside' (точка поза сценою), 'todo'."""
    path = out_root() / loc.id / f"{base}.json"
    if not path.is_file():
        return "todo"
    try:
        c = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return "todo"
    if c.get("half_km") != half_km:
        return "todo"
    if c.get("item") is None:
        return "outside"
    return "ok" if (out_root() / loc.id / c["item"]["image"]).is_file() else "todo"


def analyze_scene(prod_dir: Path, locs: list[Location], half_km: float = 20.0, force: bool = False,
                  min_inside: float = 0.25) -> dict[str, str]:
    """Аналіз однієї сцени для списку точок. Повертає {id точки: ok|outside|cache|error: ...}."""
    meta = json.loads((prod_dir / "product.json").read_text(encoding="utf-8")) if (prod_dir / "product.json").is_file() else {}
    start = meta.get("start", "")
    base = base_of(start, prod_dir.name)
    result: dict[str, str] = {}
    todo = []
    for loc in locs:
        if not force and cache_state(loc, base, half_km) != "todo":
            result[loc.id] = "cache"
        else:
            todo.append(loc)
    if not todo:
        return result
    tifs = _tiffs(prod_dir)
    if not tifs:
        return {**result, **{l.id: "error: немає tiff" for l in todo}}
    tif = tifs[0]
    try:
        gm = imagery.read_geomap(tif)
        arr = imagery.open_array(tif)
        bm = imagery.detect_bands(arr)
    except Exception as exc:
        return {**result, **{l.id: f"error: {type(exc).__name__}: {exc}" for l in todo}}
    grids = data_dir() / "grids"
    grids.mkdir(parents=True, exist_ok=True)
    gpath = grids / f"{prod_dir.name}.npz"
    if not gpath.exists():
        np.savez_compressed(gpath, excess=bm.excess.astype(np.float16), edges=bm.edges, group=bm.group)
    esa = esa_summary(prod_dir.name)
    for loc in todo:
        d = out_root() / loc.id
        d.mkdir(parents=True, exist_ok=True)
        cache = d / f"{base}.json"
        try:
            win = imagery.northup_window(arr, gm, loc.lat, loc.lon, half_km, min_inside=min_inside)
            if win is None:
                cache.write_text(json.dumps({"half_km": half_km, "item": None}), encoding="utf-8")
                result[loc.id] = "outside"
                continue
            imagery.window_png(win, d / f"{base}.png")
            imagery.band_overlay_png(bm, win, d / f"{base}_band.png")
            item = {
                "id": prod_dir.name, "sat": prod_dir.name[:3],
                "pass": "AM" if start[11:13] < "12" else "PM",
                "start": start, "image": f"{base}.png", "overlay": f"{base}_band.png",
                "bounds": list(win.bounds), "geo_rms_px": round(gm.rms_px, 2), "coverage": round(win.coverage, 2),
                "scene": imagery.band_scene_metrics(bm), "window": imagery.band_window_metrics(bm, win),
                "esa": esa,
            }
            cache.write_text(json.dumps({"half_km": half_km, "item": item}, ensure_ascii=False), encoding="utf-8")
            result[loc.id] = "ok"
        except Exception as exc:
            result[loc.id] = f"error: {type(exc).__name__}: {exc}"
    del arr
    return result


def write_index(loc: Location, half_km: float = 20.0) -> int:
    d = out_root() / loc.id
    items = []
    if d.is_dir():
        for p in d.glob("*.json"):
            if p.name == "index.json":
                continue
            try:
                c = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if c.get("item") and c.get("half_km") == half_km:
                items.append(c["item"])
    if not items:
        return 0
    items.sort(key=lambda i: i["start"])
    index = {"location": loc.id, "name": loc.name, "lat": loc.lat, "lon": loc.lon, "half_km": half_km,
             "method": "noise-floor excess (dB), rows/8, 24 range blocks",
             "event": loc.event or None, "items": items}
    (d / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(items)


def backfill_esa(session, tokens, log=print) -> None:
    """Додає звіт ESA до вже пораховані сцен (малий XML, tiff не потрібен)."""
    raw = data_dir() / "raw"
    img = data_dir() / "images"
    todo = []
    for p in out_root().glob("*/*.json"):
        if p.name == "index.json":
            continue
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        it = c.get("item")
        if it and "esa" not in it:
            todo.append((p, c))
    if not todo:
        return
    log(f"Звіт ESA про завади: донаповнюю {len(todo)} вже оброблених знімків…")
    prods: dict[str, dict | None] = {}
    for n, (p, c) in enumerate(todo, 1):
        it = c["item"]
        meta = prods.get(it["id"])
        if it["id"] not in prods:
            mp = img / it["id"] / "product.json"
            meta = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else None
            prods[it["id"]] = meta
        esa = None
        if meta:
            try:
                prod = Product(**{k: meta[k] for k in ("id", "name", "start", "footprint")})
                fetch_rfi_annotation(session, tokens, prod, raw)
                esa = esa_summary(prod.name)
            except Exception as exc:
                log(f"  ESA {it['id'][:20]}: {type(exc).__name__}")
        it["esa"] = esa
        p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        if n % 20 == 0:
            log(f"  ESA: {n}/{len(todo)}")


def _windows(start: date, end: date, step: int) -> list[tuple[date, date]]:
    out, d = [], start
    while d < end:
        out.append((d, min(d + timedelta(days=step), end)))
        d += timedelta(days=step)
    return out


def make_plan(session, locs: list[Location], start: date, end: date, step_days: int,
              hours: tuple[int, int], product: str, replan: bool, log=print) -> dict[str, list[Product]]:
    """Для кожної точки: найраніша сцена потрібного часу доби в кожному вікні. Кеш у data/plan.json."""
    path = data_dir() / "plan.json"
    params = {"start": start.isoformat(), "end": end.isoformat(), "step": step_days, "hours": list(hours),
              "product": product}
    cache = {"params": params, "locs": {}}
    if path.is_file() and not replan:
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if old.get("params") == params:
                cache = old
        except ValueError:
            pass
    wins = _windows(start, end, step_days)
    for n, loc in enumerate(locs, 1):
        if loc.id in cache["locs"]:
            continue
        chosen: dict[str, Product] = {}
        for ws, we in wins:
            found = catalogue.search(session, loc.bbox(), ws, we, 30, product)
            cand = [p for p in found if hours[0] <= int(p.start[11:13]) < hours[1]]
            if cand:
                chosen.setdefault(cand[0].id, cand[0])
        cache["locs"][loc.id] = [asdict(p) for p in sorted(chosen.values(), key=lambda p: p.start)]
        path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        log(f"План {n}/{len(locs)}: {loc.name}: сцен {len(chosen)} із {len(wins)} вікон")
    return {k: [Product(**d) for d in v] for k, v in cache["locs"].items()}


def _fmt_dur(sec: float) -> str:
    sec = int(max(sec, 0))
    h, m = sec // 3600, (sec % 3600) // 60
    return f"{h} год {m:02d} хв" if h else f"{m} хв"


def _part_bytes(img_dir: Path) -> int:
    total = 0
    for p in img_dir.glob("*/*.part"):
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


def run(locs: list[Location], start: date, end: date, step_days: int, hours: tuple[int, int],
        workers: int, min_free_gb: float, delete_tiff: bool, half_km: float, pol: str,
        product: str, replan: bool, log=print) -> int:
    session = new_session()
    plan = make_plan(session, locs, start, end, step_days, hours, product, replan, log)
    order = {l.id: i for i, l in enumerate(locs)}
    by_id = {l.id: l for l in locs}

    scenes: dict[str, dict] = {}
    for loc_id, prods in plan.items():
        if loc_id not in by_id:
            continue  # точка з кешу плану, яку зараз не обробляємо
        for p in prods:
            s = scenes.setdefault(p.id, {"product": p, "locs": []})
            s["locs"].append(by_id[loc_id])
    items = sorted(scenes.values(), key=lambda s: (min(order[l.id] for l in s["locs"]), s["product"].start))

    img_dir = data_dir() / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = data_dir() / "raw"
    pending, need_dl = [], []
    for s in items:
        p = s["product"]
        base = base_of(p.start, p.name)
        if all(cache_state(l, base, half_km) != "todo" for l in s["locs"]):
            continue
        pending.append(s)
        if not _tiffs(img_dir / p.name):
            need_dl.append(s)
    log(f"Усього сцен у плані: {len(items)}; потрібно обробити: {len(pending)}; з них скачати: {len(need_dl)}")
    if not pending:
        log("Нічого робити: усе вже пораховано.")
    user, pwd = credentials()
    main_tokens = TokenProvider(user, pwd, session)
    backfill_esa(session, main_tokens, log)

    tls = threading.local()

    def ctx():
        if not hasattr(tls, "tokens"):
            tls.session = new_session()
            tls.tokens = TokenProvider(user, pwd, tls.session)
        return tls.session, tls.tokens

    def download(s: dict) -> int:
        p: Product = s["product"]
        sess, tok = ctx()
        last: Exception | None = None
        for attempt in range(1, 4):
            if shutil.disk_usage(img_dir).free < min_free_gb * 1024**3:
                raise RuntimeError(f"мало місця (< {min_free_gb} ГБ)")
            try:
                path = fetch_measurement(sess, tok, p, img_dir, pol)
                fetch_rfi_annotation(sess, tok, p, raw_dir, pol)
                return path.stat().st_size
            except Exception as exc:
                last = exc
                time.sleep(20 * attempt)
        raise RuntimeError(f"{type(last).__name__}: {last}")

    t0 = time.monotonic()
    state = {"done": 0, "failed": 0, "dl_bytes": 0, "dl_done": 0}
    failed_log = data_dir() / "failed.txt"
    n_total = len(pending)
    dl_total = len(need_dl)

    def eta() -> str:
        elapsed = time.monotonic() - t0
        got = state["dl_bytes"] + _part_bytes(img_dir)
        if dl_total == state["dl_done"]:
            return "решта лише аналіз"
        if got < 50 * 1024**2 or elapsed < 30:
            return "рахую швидкість…"
        speed = got / elapsed  # байт/с, сумарно по всіх потоках
        avg = state["dl_bytes"] / state["dl_done"] if state["dl_done"] else DEFAULT_GB * 1024**3
        left = max((dl_total - state["dl_done"]) * avg - _part_bytes(img_dir), 0)
        sec = left / speed
        finish = datetime.fromtimestamp(time.time() + sec).strftime("%d.%m %H:%M")
        return f"{speed * 60 / 1024**3:.2f} ГБ/хв, лишилось ≈ {_fmt_dur(sec)} (готово ~{finish})"

    def process(s: dict, dl_size: int | None) -> None:
        p: Product = s["product"]
        t = time.monotonic()
        res = analyze_scene(img_dir / p.name, s["locs"], half_km)
        errs = {k: v for k, v in res.items() if v.startswith("error")}
        names = ", ".join(l.id for l in s["locs"])
        if errs:
            state["failed"] += 1
            with failed_log.open("a", encoding="utf-8") as fh:
                fh.write(f"{p.name} {errs}\n")
            log(f"[{state['done'] + state['failed']}/{n_total}] ПОМИЛКА аналізу {p.start[:10]} {p.name[:3]} ({names}): "
                f"{next(iter(errs.values()))[:120]}")
            return
        if delete_tiff:
            for tf in _tiffs(img_dir / p.name):
                tf.unlink(missing_ok=True)
        state["done"] += 1
        size = f"{dl_size / 1024**3:.2f} ГБ" if dl_size else "з диска"
        pct = 100 * (state["done"] + state["failed"]) / max(n_total, 1)
        log(f"[{state['done'] + state['failed']}/{n_total} {pct:3.0f}%] ОК {p.start[:10]} {p.name[:3]} {size}, "
            f"аналіз {time.monotonic() - t:.0f} с ({names}) | {eta()}")

    def fail_download(s: dict, exc: Exception) -> None:
        p = s["product"]
        state["failed"] += 1
        with failed_log.open("a", encoding="utf-8") as fh:
            fh.write(f"{p.name} download: {exc}\n")
        log(f"[{state['done'] + state['failed']}/{n_total}] ПОМИЛКА завантаження {p.start[:10]} {p.name[:3]}: {str(exc)[:120]}")

    ex = ThreadPoolExecutor(max_workers=max(workers, 1))
    try:
        futs = {ex.submit(download, s): s for s in need_dl}
        dl_ids = {s["product"].id for s in need_dl}
        on_disk = [s for s in pending if s["product"].id not in dl_ids]
        for s in on_disk:  # поки йде завантаження, обробляємо те, що вже лежить на диску
            process(s, None)
        last_beat = time.monotonic()
        while futs:
            done, _ = wait(list(futs), timeout=60, return_when=FIRST_COMPLETED)
            if not done and time.monotonic() - last_beat >= 60:
                last_beat = time.monotonic()
                log(f"… качається ({len(futs)} у черзі/роботі, часткових файлів {_part_bytes(img_dir) / 1024**3:.2f} ГБ) | {eta()}")
            for f in done:
                s = futs.pop(f)
                try:
                    size = f.result()
                except Exception as exc:
                    state["dl_done"] += 1
                    fail_download(s, exc)
                    continue
                state["dl_bytes"] += size
                state["dl_done"] += 1
                process(s, size)
    except KeyboardInterrupt:
        log("Зупинено (Ctrl+C). Частково скачані файли буде перекачано; усе пораховане збережено.")
        os._exit(130)
    ex.shutdown()

    for loc in locs:
        n = write_index(loc, half_km)
        if n:
            log(f"Індекс {loc.id}: знімків {n}")
    log(f"Готово: оброблено {state['done']}, помилок {state['failed']}, за {_fmt_dur(time.monotonic() - t0)}."
        + (f" Помилки записані в {failed_log}" if state["failed"] else ""))
    return 0 if not state["failed"] else 1
