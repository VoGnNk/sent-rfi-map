"""Спектр модуляції потужності уздовж дальності: імпульсна завада з періодом T дає піки на частоті 1/T.
Порівнює «сильні» рядки з «чистими» у тій самій підсмузі.
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_modspec.py <SAFE> <iwN> <сильні y0 y1> <чисті y0 y1>"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff  # noqa: E402

FS = 64.345e6
SEG = 8192
safe, iw = Path(sys.argv[1]), sys.argv[2]
sy0, sy1, cy0, cy1 = (int(v) for v in sys.argv[3:7])
t = SlcTiff(next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff")))


def psd(y0: int, y1: int):
    x = t.read_lines(y0, y1)
    acc, n = None, 0
    for r in range(x.shape[0]):
        row = x[r, 800:24800]
        if np.mean(row != 0) < 0.99:
            continue
        p = np.abs(row) ** 2
        ma = np.convolve(p, np.ones(2048) / 2048, mode="same")
        m = p / (ma + 1e-9) - 1.0          # відносна флуктуація навколо повільного тренду
        for k in range(0, len(m) - SEG, SEG):
            s = np.abs(np.fft.rfft(m[k : k + SEG] * np.hanning(SEG))) ** 2
            acc = s if acc is None else acc + s
            n += 1
    return acc / max(n, 1), n


S, ns = psd(sy0, sy1)
C, nc = psd(cy0, cy1)
t.close()
f = np.fft.rfftfreq(SEG, 1 / FS)
ratio = S / (C + 1e-12)
print("сегментів сильних/чистих:", ns, nc)
print("середнє співвідношення S/C: %.2f" % ratio[10:].mean())
# локальні піки співвідношення
sm = np.convolve(ratio, np.ones(5) / 5, mode="same")
idx = [i for i in range(20, len(ratio) - 20) if ratio[i] > 3 * np.median(ratio[max(0, i - 60) : i + 60])]
idx.sort(key=lambda i: -ratio[i])
seen = []
for i in idx:
    if all(abs(i - j) > 4 for j in seen):
        seen.append(i)
    if len(seen) >= 12:
        break
for i in seen:
    print("частота модуляції %.3f МГц (період %.2f мкс), S/C = %.1f" % (f[i] / 1e6, 1e6 / f[i], ratio[i]))
# загальна форма: у смугах по 1 МГц
for lo in (0, 1, 2, 4, 8, 16):
    m = (f >= lo * 1e6) & (f < (lo * 2 if lo else 1) * 1e6)
    print("смуга %g-%g МГц: S/C = %.2f" % (lo, lo * 2 if lo else 1, ratio[m].mean()))
