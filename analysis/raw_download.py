"""Качає RAW (Level-0) VV: .dat з пакетами, -annot.dat, -index.dat, для вказаних дат над точкою. 4 потоки, існуючі повні файли пропускає.
Запуск: .venv\\Scripts\\python.exe analysis\\raw_download.py kerch_bridge 2025-11-08 2025-12-31 2026-11-08 2026-11-16"""
from __future__ import annotations
import json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider
from rfi_probe.catalogue import search
from rfi_probe.config import credentials, data_dir
from rfi_probe.download import _nodes_url, _root_node
from rfi_probe.http import new_session, safe_get

WORKERS = 4
tls = threading.local()
user, pwd = credentials()
lock = threading.Lock()
stat = {"b": 0, "t0": time.monotonic()}


def sess():
    if not hasattr(tls, "s"):
        tls.s = new_session(); tls.t = TokenProvider(user, pwd, tls.s)
    return tls.s, tls.t


def fetch(job):
    prod, name, size = job
    s, t = sess()
    dest = data_dir() / "raw_l0" / prod.name / name
    if dest.exists() and size and dest.stat().st_size == size:
        return f"є {name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    url = _nodes_url(prod, [_root_node(prod), name]) + "/$value"
    total = 0
    with safe_get(s, url, token=t.token(), stream=True) as r, open(tmp, "wb") as fh:
        for ch in r.iter_content(chunk_size=4 * 1024 * 1024):
            fh.write(ch); total += len(ch)
            with lock:
                stat["b"] += len(ch)
    if size and total != size:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"розмір {total} != {size}: {name}")
    os.replace(tmp, dest)
    return f"ок {name} {total/1e9:.2f} ГБ"


def main():
    loc = sys.argv[1]
    cfg = json.loads((ROOT / "config" / "locations.json").read_text(encoding="utf-8"))
    items = cfg if isinstance(cfg, list) else cfg.get("locations", cfg)
    p = next(x for x in items if x["id"] == loc)
    s, t = sess()
    jobs = []
    for d in sys.argv[2:]:
        d0 = date.fromisoformat(d)
        for pr in search(s, (p["lon"] - .03, p["lat"] - .03, p["lon"] + .03, p["lat"] + .03), d0, d0 + timedelta(days=1), 10, "IW_RAW_"):
            nodes = safe_get(s, _nodes_url(pr, [_root_node(pr)]) + "/Nodes", token=t.token()).json().get("result", [])
            for n in nodes:
                nm = n["Name"]
                if "-vv-" in nm and nm.endswith(".dat"):
                    jobs.append((pr, nm, int(n.get("ContentLength", 0))))
    tot = sum(j[2] for j in jobs)
    print(f"файлів {len(jobs)}, {tot/1e9:.1f} ГБ, потоків {WORKERS}", flush=True)
    done = 0
    with ThreadPoolExecutor(WORKERS) as ex:
        for f in as_completed([ex.submit(fetch, j) for j in sorted(jobs, key=lambda j: -j[2])]):
            done += 1
            try:
                msg = f.result()
            except Exception as e:  # noqa: BLE001
                msg = f"ПОМИЛКА {e}"
            print(f"[{done}/{len(jobs)}] {msg}", flush=True)


if __name__ == "__main__":
    main()
