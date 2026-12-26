"""Типи завад за сирими записами точок: качає RAW (≈0,9 ГБ), класифікує сигнали (rfi_probe.signals), зберігає компактний результат, файл видаляє.

Качає в 4 потоки, рахує в 4 процеси. Готові сцени пропускає, тож можна переривати й запускати знову.
    .venv\\Scripts\\python.exe -X utf8 analysis\\signals_collect.py kerch_bridge [--only 20261109,20261220]
    .venv\\Scripts\\python.exe -X utf8 analysis\\signals_collect.py saky novorossiysk control     # кілька точок по черзі, від новіших
Точка control: спокійне місце далеко від війни (захід Ірландії), для порівняння. Дати бере найближчі до дат Новоросійська.
Записи, вже пораховані для моста, копіює, а не качає.
Вихід (міст): data/analysis/raw/signals/<дата>.json; інші точки: data/analysis/raw/signals/<точка>/<дата>.json та приклади спектрограм web/public/data/signals/<точка>/<дата>_<тип>.jpg
"""
from __future__ import annotations
import argparse, datetime as dt, json, shutil, sys, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(Path(__file__).resolve().parent))
OUT = ROOT / "data/analysis/raw/signals"
ECHO = ROOT / "data/analysis/raw/echo"
BRIDGE = "kerch_bridge"
CONTROL = {"id": "control", "lat": 53.20, "lon": -9.30}


def dirs(loc: str) -> tuple[Path, Path, Path]:
    """(сигнали, ехо-ознаки, приклади спектрограм). Міст лишається у старих папках, інші точки мають свої, щоб дати не змішувались."""
    if loc == BRIDGE:
        return OUT, ECHO, ROOT / "web/public/data/signals" / loc
    return OUT / loc, ECHO / loc, OUT / loc / "img"


def save_npz(path: Path, **arrays) -> None:
    """Через тимчасовий файл: вимкнення живлення посеред запису не лишить пошкоджений результат."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, **arrays)
    tmp.replace(path)


def analyse(dat: str, date: str, loc: str) -> str:
    from PIL import Image
    from rfi_probe.features import raw_echo_features
    from rfi_probe.signals import scene_signals
    out, echo_dir, img_dir = dirs(loc)
    ef = echo_dir / f"{date}.npz"
    echo = dict(np.load(ef)) if ef.exists() else raw_echo_features(Path(dat))
    if not ef.exists():
        save_npz(ef, **echo)
    r = scene_signals(Path(dat), echo, step=16, n_examples=1)
    img_dir.mkdir(parents=True, exist_ok=True)
    exs = []
    for kind, lst in r["examples"].items():
        for e in lst[:1]:
            im = e.pop("img"); lo, hi = np.percentile(im, [5, 99.7])
            name = f"{date}_{kind}.jpg"
            Image.fromarray((np.clip((im - lo) / max(hi - lo, 1e-6), 0, 1) * 255).astype(np.uint8)).resize((720, 360), Image.BILINEAR).save(img_dir / name, quality=72)
            exs.append(dict(kind=kind, img=name, **e))
    out.mkdir(parents=True, exist_ok=True)
    T = {f"{i}_{iw}_{k}": v for i, (iw, ln, a, q) in enumerate(r["tracks"]) for k, v in (("ln", ln), ("f", a), ("q", q))}
    save_npz(out / f"{date}_tracks.npz", **T)
    tmp = out / f"{date}.part"   # json останнім: його наявність означає, що сцена готова повністю
    tmp.write_text(json.dumps({"date": date, "rows": r["rows"], "examples": exs}, default=float), encoding="utf-8"); tmp.replace(out / f"{date}.json")
    n = len(r["rows"]); c = {k: sum(k in x["kinds"] for x in r["rows"]) for k in ("sweep", "cw", "pulse", "noise")}
    return " ".join(f"{k} {100*v/n:.1f}%" for k, v in c.items())


def index_items(loc: str) -> list[dict]:
    return json.loads((ROOT / "web/public/data/images" / loc / "index.json").read_text(encoding="utf-8"))["items"]


def control_items(C) -> list[dict]:
    """Для кожної дати Новоросійська найближчий (до 6 днів) запис контрольного місця, без повторів. Список зберігається."""
    from rfi_probe.catalogue import search
    f = OUT / "control" / "plan.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    want = sorted(dt.datetime.fromisoformat(i["start"][:19]) for i in index_items("novorossiysk"))
    s, _ = C.sess(); la, lo = CONTROL["lat"], CONTROL["lon"]
    prods, d, end = [], want[0].date() - dt.timedelta(days=6), want[-1].date() + dt.timedelta(days=7)
    while d < end:   # каталог приймає діапазон до року
        e = min(d + dt.timedelta(days=300), end)
        prods += search(s, (lo - .03, la - .03, lo + .03, la + .03), d, e, 1000, "IW_RAW_"); d = e
    T = sorted({C._parse_name_times(p.name)[0] for p in prods if "_0SDV_" in p.name})
    out: dict[str, dict] = {}
    for w in want:
        near = min(T, key=lambda t: abs(t - w), default=None)
        if near and abs(near - w) <= dt.timedelta(days=6):
            out[f"{near:%Y%m%d}"] = {"id": f"control_{near:%Y%m%d}", "start": (near + dt.timedelta(seconds=3)).isoformat()}
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(list(out.values())), encoding="utf-8")
    return list(out.values())


def reuse_bridge(loc: str, todo: dict) -> list[str]:
    """Той самий знімок, що й у моста: копіюємо готовий результат."""
    done, ids = [], {i["id"] for i in index_items(BRIDGE)}
    out, echo_dir, img = dirs(loc); bo, be, bi = dirs(BRIDGE)
    for d, it in todo.items():
        if it["id"] in ids and all(p.exists() for p in (bo / f"{d}.json", bo / f"{d}_tracks.npz", be / f"{d}.npz")):
            for x in (out, echo_dir, img): x.mkdir(parents=True, exist_ok=True)
            for p in bi.glob(f"{d}_*.jpg"): shutil.copy2(p, img / p.name)
            shutil.copy2(be / f"{d}.npz", echo_dir); shutil.copy2(bo / f"{d}_tracks.npz", out); shutil.copy2(bo / f"{d}.json", out)
            done.append(d)
    return done


def main() -> None:
    import collect_all as C
    from itertools import zip_longest
    from rfi_probe.locations import load_locations
    ap = argparse.ArgumentParser(); ap.add_argument("location", nargs="+"); ap.add_argument("--only", default=""); ap.add_argument("--net", type=int, default=4); ap.add_argument("--procs", type=int, default=3); a = ap.parse_args()
    known = {l.id: {"id": l.id, "lat": l.lat, "lon": l.lon} for l in load_locations()} | {"control": CONTROL}
    only = set(filter(None, a.only.split(",")))
    queues = []
    for name in a.location:
        items = control_items(C) if name == "control" else index_items(name)
        todo = {i["start"][:10].replace("-", ""): i for i in items}
        todo = {d: i for d, i in todo.items() if (not only or d in only) and not (dirs(name)[0] / f"{d}.json").exists()}
        copied = reuse_bridge(name, todo) if name != BRIDGE else []
        todo = {d: i for d, i in todo.items() if d not in copied}
        print(f"{name}: усього {len(items)}, узято з моста {len(copied)}, до обробки {len(todo)}", flush=True)
        queues.append([(name, d, i) for d, i in sorted(todo.items(), reverse=True)])
    jobs = [j for row in zip_longest(*queues) for j in row if j]   # точки чергуються: порівнювати можна вже за частиною
    net, t0, done = threading.Semaphore(a.net), time.time(), [0]
    with ProcessPoolExecutor(a.procs) as pool, ThreadPoolExecutor(a.net + a.procs - 1) as ex:
        def one(job):
            name, date, it = job; base = None
            try:
                with net:
                    start = dt.datetime.fromisoformat(it["start"].replace("Z", "")).replace(microsecond=0)
                    prod = C.best_product("IW_RAW_", known[name], start)
                    n = next(n for n in C.list_nodes(prod, []) if "-vv-" in n["Name"] and n["Name"].endswith(".dat") and not n["Name"].endswith(("annot.dat", "index.dat")))
                    keep = ROOT / "data/raw_l0" / prod.name / n["Name"]
                    if keep.exists() and keep.stat().st_size == int(n["ContentLength"]):
                        dat = keep
                    else:
                        base = C.TMP / f"sig_{name}_{date}"; dat = base / n["Name"]
                        C.download(prod, [n["Name"]], int(n["ContentLength"]), dat, date)
                msg = pool.submit(analyse, str(dat), date, name).result()
            except Exception as e:  # noqa: BLE001
                msg = f"ПОМИЛКА {type(e).__name__}: {str(e)[:120]}"
            finally:
                if base: shutil.rmtree(base, ignore_errors=True)
            done[0] += 1
            print(f"{dt.datetime.now():%H:%M:%S} [{done[0]}/{len(jobs)}] {name} {date} {msg}  ({(time.time()-t0)/60:.0f} хв)", flush=True)
        list(ex.map(one, jobs))


if __name__ == "__main__":
    main()
