"""Вирізає з кожного скачаного tiff вікно точки (північ угорі, 50 м/піксель) і кешує його в data/windows/<точка>/.

Запуск:  .venv\\Scripts\\python.exe analysis\\windows.py kerch_bridge
У кеші: db (інтенсивність, дБ, float16, NaN = немає даних), row/col (індекси вихідного знімка), метадані.
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import imagery  # noqa: E402
from rfi_probe.config import data_dir  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402


def main() -> None:
    loc = next(l for l in load_locations() if l.id == sys.argv[1])
    out = data_dir() / "windows" / loc.id
    out.mkdir(parents=True, exist_ok=True)
    for d in sorted(glob.glob(str(data_dir() / "images" / "*.SAFE"))):
        tifs = glob.glob(d + "\\*.tiff")
        name = Path(d).name
        dest = out / f"{name}.npz"
        if not tifs or dest.exists():
            continue
        try:
            arr = imagery.open_array(tifs[0])
            gm = imagery.read_geomap(tifs[0])
            w = imagery.northup_window(arr, gm, loc.lat, loc.lon, 20.0, min_inside=0.1)
        except Exception as exc:
            print(name[:40], "помилка", type(exc).__name__, exc)
            continue
        if w is None:
            print(name[:40], "точка поза сценою")
            continue
        np.savez_compressed(dest, db=w.db.astype(np.float16), row=w.row_idx.astype(np.int32), col=w.col_idx.astype(np.int32),
                            bounds=np.array(w.bounds), coverage=w.coverage, shape=np.array(arr.shape))
        print(name[:48], "вікно", w.db.shape, "покриття %.2f" % w.coverage, flush=True)


if __name__ == "__main__":
    main()
