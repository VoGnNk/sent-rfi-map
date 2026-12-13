"""Карта потужності SLC в координатах (рядок, відлік по дальності) для вибраного інтервалу рядків: видно імпульсну структуру завади.
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_pulses.py <SAFE> <iwN> <y0> <y1> <вихід.png>"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff  # noqa: E402

safe, iw, y0, y1, out = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), Path(sys.argv[5])
tif = next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff"))
t = SlcTiff(tif)
x = t.read_lines(y0, y1)
t.close()
B = 32
n = x.shape[1] // B
p = (np.abs(x[:, : n * B]) ** 2).reshape(x.shape[0], n, B).mean(-1)
db = 10 * np.log10(p + 1e-6)
ok = p > 0
ref = np.nanmedian(np.where(ok, db, np.nan), axis=0)
d = db - np.nanmedian(db[ok])
lo, hi = np.percentile(d[ok], [5, 99])
img = (np.clip((d - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)
Image.fromarray(img).save(out)
print("рядків", x.shape[0], "блоків по дальності", n, "дБ діапазон", round(float(lo), 1), round(float(hi), 1))
# по-рядкова потужність
lp = db[:, 100:-100].mean(1)
print("потужність по рядках (кожен 100-й), дБ:", np.round(lp[::100], 1).tolist())
# періодичність по дальності: автокореляція потужності в найсильніших рядках
top = np.argsort(lp)[-20:]
a = []
for r in top:
    v = p[r, 20:-20]; v = (v - v.mean()) / (v.std() + 1e-9)
    ac = np.correlate(v, v, "full")[len(v) - 1 :] / len(v)
    a.append(ac)
ac = np.mean(a, 0)
pk = [(i * B / 64.35e6 * 1e6, round(float(ac[i]), 3)) for i in range(5, min(2000, len(ac) - 1)) if ac[i] > ac[i - 1] and ac[i] > ac[i + 1] and ac[i] > 0.1]
print("піки автокореляції по дальності (мкс, значення):", pk[:12])
