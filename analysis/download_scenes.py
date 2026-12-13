"""Докачує tiff (VV) і noise-анотацію для всіх сцен точки, які є в її index.json. Існуючі файли пропускає.

Запуск:  .venv\\Scripts\\python.exe analysis\\download_scenes.py kerch_bridge [workers]
"""
from __future__ import annotations

import json
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider  # noqa: E402
from rfi_probe.catalogue import Product  # noqa: E402
from rfi_probe.config import credentials, data_dir  # noqa: E402
from rfi_probe.download import fetch_measurement, fetch_rfi_annotation  # noqa: E402
from rfi_probe.http import new_session  # noqa: E402


def main() -> None:
    loc = sys.argv[1]
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    idx = json.loads((ROOT / "web" / "public" / "data" / "images" / loc / "index.json").read_text(encoding="utf-8"))
    names = sorted({i["id"] for i in idx["items"]})
    img, raw = data_dir() / "images", data_dir() / "raw"
    user, pwd = credentials()
    tls = threading.local()
    done = {"n": 0, "bytes": 0}
    t0 = time.monotonic()

    def work(name: str) -> str:
        meta = json.loads((img / name / "product.json").read_text(encoding="utf-8"))
        prod = Product(**{k: meta[k] for k in ("id", "name", "start", "footprint")})
        if not hasattr(tls, "s"):
            tls.s = new_session()
            tls.t = TokenProvider(user, pwd, tls.s)
        last = None
        for attempt in range(1, 4):
            if shutil.disk_usage(img).free < 12 * 1024**3:
                raise RuntimeError("мало місця")
            try:
                p = fetch_measurement(tls.s, tls.t, prod, img)
                fetch_rfi_annotation(tls.s, tls.t, prod, raw, "vv", "calibration", "noise")
                done["bytes"] += p.stat().st_size
                return name
            except Exception as exc:
                last = exc
                time.sleep(20 * attempt)
        raise RuntimeError(f"{name}: {type(last).__name__}")

    print(f"Сцен: {len(names)}, потоків: {workers}", flush=True)
    failed = []
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(work, n) for n in names]
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as exc:
                failed.append(str(exc))
            done["n"] += 1
            el = (time.monotonic() - t0) / 60
            rate = done["bytes"] / 1024**3 / max(el, 1e-6)
            left = (len(names) - done["n"]) * 0.82 / max(rate, 1e-6)
            print(f"[{done['n']}/{len(names)}] {rate:.2f} ГБ/хв, лишилось ≈ {left:.0f} хв", flush=True)
    print("Помилки:", failed or "нема", flush=True)


if __name__ == "__main__":
    main()
