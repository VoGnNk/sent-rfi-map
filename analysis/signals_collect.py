"""Типи завад для всіх сцен моста: качає RAW (≈0,9 ГБ), класифікує сигнали (rfi_probe.signals), зберігає компактний результат, файл видаляє.

Качає в 4 потоки, рахує в 4 процеси. Готові сцени пропускає, тож можна переривати й запускати знову.
    .venv\\Scripts\\python.exe -X utf8 analysis\\signals_collect.py kerch_bridge [--only 20261109,20261220]
Вихід: data/analysis/raw/signals/<дата>.json та приклади спектрограм web/public/data/signals/<точка>/<дата>_<тип>.jpg
"""
from __future__ import annotations
import argparse, datetime as dt, json, shutil, sys, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(Path(__file__).resolve().parent))
OUT = ROOT / "data/analysis/raw/signals"


def analyse(dat: str, date: str, loc: str) -> str:
    from PIL import Image
    from rfi_probe.features import raw_echo_features
    from rfi_probe.signals import scene_signals
    ef = ROOT / "data/analysis/raw/echo" / f"{date}.npz"
    echo = dict(np.load(ef)) if ef.exists() else raw_echo_features(Path(dat))
    if not ef.exists():
        ef.parent.mkdir(parents=True, exist_ok=True); np.savez_compressed(ef, **echo)
    r = scene_signals(Path(dat), echo, step=16, n_examples=1)
    img_dir = ROOT / "web/public/data/signals" / loc; img_dir.mkdir(parents=True, exist_ok=True)
    exs = []
    for kind, lst in r["examples"].items():
        for e in lst[:1]:
            im = e.pop("img"); lo, hi = np.percentile(im, [5, 99.7])
            name = f"{date}_{kind}.jpg"
            Image.fromarray((np.clip((im - lo) / max(hi - lo, 1e-6), 0, 1) * 255).astype(np.uint8)).resize((720, 360), Image.BILINEAR).save(img_dir / name, quality=72)
            exs.append(dict(kind=kind, img=name, **e))
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"{date}.part"
    tmp.write_text(json.dumps({"date": date, "rows": r["rows"], "examples": exs}, default=float), encoding="utf-8"); tmp.replace(OUT / f"{date}.json")
    T = {f"{i}_{iw}_{k}": v for i, (iw, ln, a, q) in enumerate(r["tracks"]) for k, v in (("ln", ln), ("f", a), ("q", q))}
    np.savez_compressed(OUT / f"{date}_tracks.npz", **T)
    n = len(r["rows"]); c = {k: sum(k in x["kinds"] for x in r["rows"]) for k in ("sweep", "cw", "pulse", "noise")}
    return " ".join(f"{k} {100*v/n:.1f}%" for k, v in c.items())


def main() -> None:
    import collect_all as C
    from rfi_probe.locations import load_locations
    ap = argparse.ArgumentParser(); ap.add_argument("location"); ap.add_argument("--only", default=""); a = ap.parse_args()
    L = next(l for l in load_locations() if l.id == a.location); loc = {"id": L.id, "lat": L.lat, "lon": L.lon}
    items = json.loads((ROOT / "web/public/data/images" / a.location / "index.json").read_text(encoding="utf-8"))["items"]
    todo = {i["start"][:10].replace("-", ""): i for i in items}
    only = set(filter(None, a.only.split(",")))
    todo = {d: i for d, i in todo.items() if (not only or d in only) and not (OUT / f"{d}.json").exists()}
    print("сцен до обробки:", len(todo), flush=True)
    net, t0, done = threading.Semaphore(4), time.time(), [0]
    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(7) as ex:
        def one(kv):
            date, it = kv; base = None
            try:
                with net:
                    start = dt.datetime.fromisoformat(it["start"].replace("Z", "")).replace(microsecond=0)
                    prod = C.best_product("IW_RAW_", loc, start)
                    n = next(n for n in C.list_nodes(prod, []) if "-vv-" in n["Name"] and n["Name"].endswith(".dat") and not n["Name"].endswith(("annot.dat", "index.dat")))
                    keep = ROOT / "data/raw_l0" / prod.name / n["Name"]
                    if keep.exists() and keep.stat().st_size == int(n["ContentLength"]):
                        dat = keep
                    else:
                        base = C.TMP / f"sig_{date}"; dat = base / n["Name"]
                        C.download(prod, [n["Name"]], int(n["ContentLength"]), dat, date)
                msg = pool.submit(analyse, str(dat), date, a.location).result()
            except Exception as e:  # noqa: BLE001
                msg = f"ПОМИЛКА {type(e).__name__}: {str(e)[:120]}"
            finally:
                if base: shutil.rmtree(base, ignore_errors=True)
            done[0] += 1
            print(f"{dt.datetime.now():%H:%M:%S} [{done[0]}/{len(todo)}] {date} {msg}  ({(time.time()-t0)/60:.0f} хв)", flush=True)
        list(ex.map(one, sorted(todo.items(), reverse=True)))


if __name__ == "__main__":
    main()
