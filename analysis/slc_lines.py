"""Середній спектр сильних і чистих рядків SLC (роздільність ~8 кГц) і пошук вузьких ліній у сильних.
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_lines.py <SAFE> <iwN> <сильні y0 y1> <чисті y0 y1>"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff  # noqa: E402

FS = 64.345e6
N = 8192
safe, iw = Path(sys.argv[1]), sys.argv[2]
sy0, sy1, cy0, cy1 = (int(v) for v in sys.argv[3:7])
t = SlcTiff(next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff")))
w = np.hanning(N).astype(np.float32)


def spec(y0, y1):
    x = t.read_lines(y0, y1)[:, 800:24800]
    nb = x.shape[1] // N
    seg = x[:, : nb * N].reshape(-1, N)
    seg = seg[np.mean(seg != 0, axis=1) > 0.99]
    return np.fft.fftshift((np.abs(np.fft.fft(seg * w, axis=1)) ** 2).mean(0)), len(seg)


S, ns = spec(sy0, sy1)
C, nc = spec(cy0, cy1)
t.close()
f = np.fft.fftshift(np.fft.fftfreq(N, 1 / FS)) / 1e6
ratio = 10 * np.log10(S / C)
inb = np.abs(f) < 22   # корисна смуга ~48 МГц
print("сегментів", ns, nc, "| відношення сильні/чисті у смузі: середнє %.1f дБ, мін %.1f, макс %.1f" % (ratio[inb].mean(), ratio[inb].min(), ratio[inb].max()))
for lo in range(-24, 24, 4):
    m = (f >= lo) & (f < lo + 4)
    print("  %+3d..%+3d МГц: надлишок %.1f дБ" % (lo, lo + 4, ratio[m].mean()))
base = np.convolve(ratio, np.ones(201) / 201, mode="same")
dev = ratio - base
idx = [i for i in np.argsort(-dev) if abs(f[i]) < 22]
seen = []
for i in idx:
    if all(abs(i - j) > 8 for j in seen):
        seen.append(i)
    if len(seen) >= 10:
        break
print("вузькі піки над плавним надлишком (відносно центру 5,405 ГГц):")
for i in sorted(seen, key=lambda i: f[i]):
    print("  %+.3f МГц  (%.4f ГГц)  +%.1f дБ над сусідами" % (f[i], 5.405 + f[i] / 1e3, dev[i]))
