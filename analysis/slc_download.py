"""Качає VV-tiff усіх підсмуг + VV-анотації SLC-продуктів у data/slc/<продукт>/. 4 потоки, існуючі повні файли пропускає.
Запуск: .venv\\Scripts\\python.exe analysis\\slc_download.py <id:назва> ...   (або без аргументів: 4 сцени мосту)"""
from __future__ import annotations
import os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider
from rfi_probe.catalogue import Product
from rfi_probe.config import credentials, data_dir
from rfi_probe.download import _nodes_url, _root_node
from rfi_probe.http import new_session, safe_get

SCENES = {
    "1bcc836a-8833-45b5-9c89-7075aaefcac0": "S1A_IW_SLC__1SDV_20251108T152807_20251108T152834_061788_07B92C_EB82.SAFE",
    "7825f5ca-bedb-4bab-8e70-10829d024c4a": "S1C_IW_SLC__1SDV_20261108T034753_20261108T034820_010240_014738_7AED.SAFE",
    "46ac9875-e182-40f7-b41c-0c4a5684d137": "S1C_IW_SLC__1SDV_20261116T152711_20261116T152738_010364_014B43_F629.SAFE",
    "eafdba40-c971-4d1f-8c60-a93cd0411db4": "S1C_IW_SLC__1SDV_20251231T033925_20251231T033952_005690_00B5D9_5728.SAFE",
}
WORKERS = 4
tls = threading.local()
lock = threading.Lock()
stat = {"bytes": 0, "t0": time.monotonic()}
user, pwd = credentials()


def sess():
    if not hasattr(tls, "s"):
        tls.s = new_session(); tls.t = TokenProvider(user, pwd, tls.s)
    return tls.s, tls.t


def jobs(prod: Product):
    s, t = sess()
    out = []
    for folder, test in (("measurement", lambda n: "-vv-" in n.lower() and n.lower().endswith(".tiff")),
                         ("annotation", lambda n: "-vv-" in n.lower() and n.lower().endswith(".xml"))):
        url = _nodes_url(prod, [_root_node(prod), folder]) + "/Nodes"
        for n in safe_get(s, url, token=t.token()).json().get("result", []):
            if test(n["Name"]):
                out.append((prod, folder, n["Name"], int(n.get("ContentLength", 0))))
    return out


def fetch(job) -> str:
    prod, folder, name, size = job
    s, t = sess()
    dest = data_dir() / "slc" / prod.name / folder / name
    if dest.exists() and size and dest.stat().st_size == size:
        return f"є  {name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    url = _nodes_url(prod, [_root_node(prod), folder, name]) + "/$value"
    total = 0
    with safe_get(s, url, token=t.token(), stream=True) as r, open(tmp, "wb") as fh:
        for ch in r.iter_content(chunk_size=4 * 1024 * 1024):
            fh.write(ch); total += len(ch)
            with lock:
                stat["bytes"] += len(ch)
    if size and total != size:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"розмір {total} != {size}: {name}")
    os.replace(tmp, dest)
    return f"ок {name} {total/1e9:.2f} ГБ"


def main():
    prods = [Product(id=i, name=n, start="", footprint="") for i, n in SCENES.items()]
    all_jobs = []
    for p in prods:
        all_jobs += jobs(p)
    big = sorted(all_jobs, key=lambda j: -j[3])
    tot = sum(j[3] for j in big)
    print(f"файлів {len(big)}, всього {tot/1e9:.1f} ГБ, потоків {WORKERS}", flush=True)
    done = 0
    with ThreadPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(fetch, j) for j in big]
        for f in as_completed(futs):
            done += 1
            el = time.monotonic() - stat["t0"]
            gb = stat["bytes"] / 1e9
            try:
                msg = f.result()
            except Exception as e:  # noqa: BLE001
                msg = f"ПОМИЛКА {e}"
            print(f"[{done}/{len(big)}] {msg} | {gb:.1f}/{tot/1e9:.1f} ГБ, {gb*1000/max(el,1):.0f} МБ/с", flush=True)


if __name__ == "__main__":
    main()
