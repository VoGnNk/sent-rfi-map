"""Збирає SLC- і RAW-ознаки для ВСІХ сцен точки: качає сцену, видобуває компактні ознаки, видаляє великі файли, бере наступну.

Для кожної сцени з index.json точки:
  1. у каталозі шукає RAW і SLC, що найбільше перекриваються за часом зі сценою;
  2. RAW (VV .dat, ≈ 0,9 ГБ): шумові пакети -> data/analysis/raw/noise/<дата>.json + .npz (потрібен sentinel1decoder);
  3. SLC (VV, три підсмуги, ≈ 4 ГБ): підлога шуму по рядках/піддіапазонах, темний спектр по бурстах, геоприв'язка
     -> data/analysis/slc/<дата>_<iw>.npz;
  4. великі файли видаляє. Готові сцени пропускає, тож можна переривати (Ctrl+C) і запускати знову.

Запуск (PowerShell, з папки проєкту):
    .venv\\Scripts\\python.exe analysis\\collect_all.py kerch_bridge --dry-run     # лише порахувати обсяг
    .venv\\Scripts\\python.exe analysis\\collect_all.py kerch_bridge --no-slc      # лише RAW (достатньо для аналізу завад), 4 потоки

Прогрес: рядок стану кожні 2 хв (скільки сцен готово, що робить кожен потік, МБ/с, орієнтовний залишок) і рядок на кожну готову сцену.
Журнал: data/collect_<точка>.log
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider  # noqa: E402
from rfi_probe.catalogue import search  # noqa: E402
from rfi_probe.config import credentials, data_dir  # noqa: E402
from rfi_probe.download import _nodes_url, _root_node  # noqa: E402
from rfi_probe.features import raw_echo_features, raw_noise_features, slc_swath_features  # noqa: E402
from rfi_probe.http import new_session, safe_get  # noqa: E402

TMP = data_dir() / "collect_tmp"
OUT_SLC = data_dir() / "analysis" / "slc"
OUT_RAW = data_dir() / "analysis" / "raw" / "noise"
OUT_ECHO = data_dir() / "analysis" / "raw" / "echo"
DONE = data_dir() / "analysis" / "collect"

tls = threading.local()
lock = threading.Lock()
state: dict = {"workers": {}, "bytes": 0, "t0": time.monotonic(), "done": 0, "failed": [], "samples": []}
LOGF = None


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%H:%M:%S} {msg}"
    with lock:
        print(line, flush=True)
        if LOGF:
            LOGF.write(line + "\n"); LOGF.flush()


def sess():
    if not hasattr(tls, "s"):
        user, pwd = credentials()
        tls.s = new_session()
        tls.t = TokenProvider(user, pwd, tls.s)
    return tls.s, tls.t


def _parse_name_times(name: str) -> tuple[dt.datetime, dt.datetime]:
    p = name.split("_")
    f = "%Y%m%dT%H%M%S"
    return dt.datetime.strptime(p[5], f), dt.datetime.strptime(p[6], f)


def best_product(token: str, loc: dict, scene_start: dt.datetime):
    """Продукт заданого типу, що найбільше перекриває 25-секундну сцену."""
    s, t = sess()
    d0 = scene_start.date()
    a0, a1 = scene_start, scene_start + dt.timedelta(seconds=25)
    for m in (.03, .3):   # контур RAW інколи трохи не доходить до точки: шукаємо ширше, доки не знайдемо запис саме цього прольоту
        best, bo = None, 0.0
        for p in search(s, (loc["lon"] - m, loc["lat"] - m, loc["lon"] + m, loc["lat"] + m), d0, d0 + dt.timedelta(days=1), 20, token):
            try:
                p0, p1 = _parse_name_times(p.name)
            except Exception:  # noqa: BLE001
                continue
            ov = (min(a1, p1) - max(a0, p0)).total_seconds()
            if ov > bo:
                best, bo = p, ov
        if best:
            return best
    return None


def list_nodes(prod, parts: list[str]) -> list[dict]:
    s, t = sess()
    url = _nodes_url(prod, [_root_node(prod)] + parts) + "/Nodes"
    return safe_get(s, url, token=t.token()).json().get("result", [])


def download(prod, parts: list[str], size: int, dest: Path, wid: str, retries: int = 4) -> None:
    if dest.exists() and size and dest.stat().st_size == size:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    last = None
    for attempt in range(retries):
        try:
            s, t = sess()
            url = _nodes_url(prod, [_root_node(prod)] + parts) + "/$value"
            total = 0
            with safe_get(s, url, token=t.token(), stream=True) as r, open(tmp, "wb") as fh:
                for ch in r.iter_content(chunk_size=4 * 1024 * 1024):
                    fh.write(ch); total += len(ch)
                    with lock:
                        state["bytes"] += len(ch)
                        w = state["workers"].get(wid)
                        if w:
                            w["got"] += len(ch)
            if size and total != size:
                raise RuntimeError(f"розмір {total} != {size}")
            os.replace(tmp, dest)
            return
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (attempt + 1))
    tmp.unlink(missing_ok=True)
    raise RuntimeError(f"{dest.name}: {type(last).__name__}: {last}")


def free_gb() -> float:
    return shutil.disk_usage(data_dir()).free / 1e9


def process_scene(item: dict, loc: dict, args) -> dict | None:
    start = dt.datetime.fromisoformat(item["start"].replace("Z", "")).replace(microsecond=0)
    date = start.strftime("%Y%m%d")
    marker = DONE / args.location / f"{date}.v2.done"
    marker_raw = DONE / args.location / f"{date}.v2.raw.done"
    if marker.exists() or (args.no_slc and marker_raw.exists()):
        return {"date": date, "skipped": True}
    wid = threading.current_thread().name
    stats = {"date": date, "slc_gb": 0.0, "raw_gb": 0.0}

    def setw(stage, total=0):
        with lock:
            state["workers"][wid] = {"date": date, "stage": stage, "got": 0, "total": total}

    while free_gb() < args.min_free_gb:
        setw("чекаю місце на диску")
        time.sleep(30)
    try:
        # ---- RAW ----
        if not args.no_raw and not ((OUT_RAW / f"{date}.json").exists() and (OUT_ECHO / f"{date}.npz").exists()):
            setw("RAW: пошук")
            prod = best_product("IW_RAW_", loc, start)
            if prod is None:
                log(f"{date}: RAW не знайдено")
            else:
                nodes = [n for n in list_nodes(prod, []) if "-vv-" in n["Name"] and n["Name"].endswith(".dat")
                         and not n["Name"].endswith(("annot.dat", "index.dat"))]
                if nodes:
                    n = nodes[0]
                    old = data_dir() / "raw_l0" / prod.name / n["Name"]
                    reuse = old.exists() and old.stat().st_size == int(n["ContentLength"])
                    dest = old if reuse else TMP / prod.name / n["Name"]
                    if not reuse:
                        setw("RAW: качаю", int(n["ContentLength"]))
                        download(prod, [n["Name"]], int(n["ContentLength"]), dest, wid)
                    setw("RAW: аналіз")
                    rows, specs = raw_noise_features(dest)
                    OUT_RAW.mkdir(parents=True, exist_ok=True)
                    OUT_ECHO.mkdir(parents=True, exist_ok=True)
                    np.savez_compressed(OUT_ECHO / f"{date}.npz", **raw_echo_features(dest))
                    np.savez_compressed(OUT_RAW / f"{date}.npz", spec=specs)
                    (OUT_RAW / f"{date}.json").write_text(json.dumps({"scene": prod.name, "rows": rows}, ensure_ascii=False), encoding="utf-8")
                    stats["raw_gb"] = round(int(n["ContentLength"]) / 1e9, 2)
                    if not args.keep and not reuse:
                        shutil.rmtree(dest.parent, ignore_errors=True)
        # ---- SLC ----
        have = all((OUT_SLC / f"{date}_{iw}.npz").exists() and "dark_db" in np.load(OUT_SLC / f"{date}_{iw}.npz").files
                   for iw in ("iw1", "iw2", "iw3"))
        if not args.no_slc and not have:
            setw("SLC: пошук")
            prod = best_product("IW_SLC_", loc, start)
            if prod is None:
                log(f"{date}: SLC не знайдено")
            else:
                meas = [n for n in list_nodes(prod, ["measurement"]) if "-vv-" in n["Name"].lower() and n["Name"].lower().endswith(".tiff")]
                anns = [n for n in list_nodes(prod, ["annotation"]) if "-vv-" in n["Name"].lower() and n["Name"].lower().endswith(".xml")]
                tot = sum(int(n["ContentLength"]) for n in meas)
                old = data_dir() / "slc" / prod.name
                reuse = old.exists() and all((old / "measurement" / n["Name"]).exists() and (old / "measurement" / n["Name"]).stat().st_size == int(n["ContentLength"]) for n in meas)
                base = old if reuse else TMP / prod.name
                if not reuse:
                    setw("SLC: качаю", tot)
                    for n in anns:
                        download(prod, ["annotation", n["Name"]], int(n["ContentLength"]), base / "annotation" / n["Name"], wid)
                    for n in sorted(meas, key=lambda n: n["Name"]):
                        download(prod, ["measurement", n["Name"]], int(n["ContentLength"]), base / "measurement" / n["Name"], wid)
                OUT_SLC.mkdir(parents=True, exist_ok=True)
                for iw in ("iw1", "iw2", "iw3"):
                    setw(f"SLC: аналіз {iw.upper()}")
                    tif = next((base / "measurement").glob(f"*-{iw}-slc-vv-*.tiff"))
                    ann = next((base / "annotation").glob(f"*-{iw}-slc-vv-*.xml"))
                    feats = slc_swath_features(tif, ann)
                    np.savez_compressed(OUT_SLC / f"{date}_{iw}.npz", **feats)
                stats["slc_gb"] = round(tot / 1e9, 2)
                if not args.keep and not reuse:
                    shutil.rmtree(base, ignore_errors=True)
        if not args.no_raw and not args.no_slc:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(json.dumps(stats), encoding="utf-8")
        elif not args.no_raw and args.no_slc:   # режим «лише RAW»
            marker_raw.parent.mkdir(parents=True, exist_ok=True)
            marker_raw.write_text(json.dumps(stats), encoding="utf-8")
        return stats
    except Exception as e:  # noqa: BLE001
        with lock:
            state["failed"].append(date)
        log(f"{date}: ПОМИЛКА {type(e).__name__}: {e}")
        return None
    finally:
        with lock:
            state["workers"].pop(wid, None)


def monitor(total: int, stop: threading.Event, mbps_guess: float, avg_gb: float) -> None:
    while not stop.wait(120):
        with lock:
            now = time.monotonic()
            state["samples"].append((now, state["bytes"]))
            state["samples"] = [s for s in state["samples"] if now - s[0] <= 90]
            a, b = state["samples"][0], state["samples"][-1]
            speed = (b[1] - a[1]) / max(b[0] - a[0], 1) / 1e6
            done, failed = state["done"], len(state["failed"])
            ws = ", ".join(f"{k[-1]}:{v['date'][2:]} {v['stage']}" + (f" {v['got']/1e6:.0f}/{v['total']/1e6:.0f} МБ" if v["total"] else "")
                           for k, v in sorted(state["workers"].items()))
        left = total - done - failed
        sp = speed if speed > 1 else mbps_guess
        eta = left * avg_gb * 1000 / max(sp, 1) / 3600
        print(f"{dt.datetime.now():%H:%M:%S} | сцен {done}/{total} (збоїв {failed}) | {speed:5.1f} МБ/с | вільно {free_gb():.0f} ГБ | "
              f"залишилось ≈ {eta:.1f} год | {ws}", flush=True)


def main() -> None:
    global LOGF
    ap = argparse.ArgumentParser()
    ap.add_argument("location")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="", help="лише ці дати YYYYMMDD через кому")
    ap.add_argument("--limit", type=int, default=0, help="обробити лише перші N сцен (для перевірки)")
    ap.add_argument("--dry-run", action="store_true", help="лише знайти продукти й порахувати обсяг")
    ap.add_argument("--no-raw", action="store_true")
    ap.add_argument("--no-slc", action="store_true")
    ap.add_argument("--keep", action="store_true", help="не видаляти скачані файли")
    ap.add_argument("--min-free-gb", type=float, default=12.0)
    ap.add_argument("--mbps", type=float, default=11.0, help="очікувана швидкість для оцінки часу")
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config" / "locations.json").read_text(encoding="utf-8"))
    loc = next(x for x in (cfg if isinstance(cfg, list) else cfg.get("locations", cfg)) if x["id"] == args.location)
    idx = json.loads((ROOT / "web" / "public" / "data" / "images" / args.location / "index.json").read_text(encoding="utf-8"))
    items = sorted(idx["items"], key=lambda i: i["start"])
    if args.only:
        want = set(args.only.split(","))
        items = [i for i in items if i["start"][:10].replace("-", "") in want]
    if args.limit:
        items = items[: args.limit]
    LOGF = open(data_dir() / f"collect_{args.location}.log", "a", encoding="utf-8")
    log(f"{args.location}: сцен {len(items)}, потоків {args.workers}, вільно {free_gb():.0f} ГБ")

    if args.dry_run:
        tot_slc = tot_raw = 0
        miss = 0
        for it in items:
            start = dt.datetime.fromisoformat(it["start"].replace("Z", "")).replace(microsecond=0)
            ps = best_product("IW_SLC_", loc, start)
            pr = best_product("IW_RAW_", loc, start)
            sz = rz = 0
            if ps:
                sz = sum(int(n["ContentLength"]) for n in list_nodes(ps, ["measurement"]) if "-vv-" in n["Name"].lower())
            if pr:
                rz = sum(int(n["ContentLength"]) for n in list_nodes(pr, []) if "-vv-" in n["Name"] and n["Name"].endswith(".dat")
                         and not n["Name"].endswith(("annot.dat", "index.dat")))
            if not ps or not pr:
                miss += 1
            tot_slc += sz; tot_raw += rz
            print(f"{start:%Y-%m-%d %H:%M} SLC {sz/1e9:4.1f} ГБ  RAW {rz/1e9:4.2f} ГБ" + ("" if ps and pr else "   <-- немає " + ("SLC " if not ps else "") + ("RAW" if not pr else "")), flush=True)
        t = (tot_slc + tot_raw) / 1e9
        print(f"\nРАЗОМ: SLC {tot_slc/1e9:.0f} ГБ + RAW {tot_raw/1e9:.0f} ГБ = {t:.0f} ГБ; без продукту: {miss} сцен")
        print(f"При {args.mbps:.0f} МБ/с це ≈ {t*1000/args.mbps/3600:.1f} год; одночасно на диску буде до {args.workers * 5.2:.0f} ГБ.")
        return

    stop = threading.Event()
    threading.Thread(target=monitor, args=(len(items), stop, args.mbps, 5.0), daemon=True).start()
    try:
        with ThreadPoolExecutor(args.workers, thread_name_prefix="w") as ex:
            for r in ex.map(lambda it: process_scene(it, loc, args), items):
                if r and not r.get("skipped"):
                    with lock:
                        state["done"] += 1
                    log(f"[{state['done']}/{len(items)}] {r['date']} готово: SLC {r['slc_gb']} ГБ, RAW {r['raw_gb']} ГБ")
                elif r:
                    with lock:
                        state["done"] += 1
    except KeyboardInterrupt:
        log("Перервано. Запусти ту саму команду ще раз: готові сцени пропустяться.")
    finally:
        stop.set()
    log(f"Підсумок: готово {state['done']} із {len(items)}, збоїв {len(state['failed'])}: {state['failed']}")


if __name__ == "__main__":
    main()
