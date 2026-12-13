"""Зведення по всіх SLC-сценах/підсмугах: сила завади, плоскість надлишку по частоті, вузькі лінії, піки модуляції.
Для кожної підсмуги: профіль потужності по рядках (кожен 20-й), вікно 600 рядків із максимумом (сильне) і з найнижчою
потужністю (чисте), далі спектр і спектр модуляції як у slc_lines.py / slc_modspec.py.
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_summary.py"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff  # noqa: E402

FS, N, SEG, WIN = 64.345e6, 8192, 8192, 600
w = np.hanning(N).astype(np.float32)
f = np.fft.fftshift(np.fft.fftfreq(N, 1 / FS)) / 1e6
fm = np.fft.rfftfreq(SEG, 1 / FS) / 1e6
LABEL = {"20251108": "08.11.2025 S1A вечір (спокійно)", "20261108": "08.11.2026 S1C ранок (сильно)",
         "20261116": "16.11.2026 S1C вечір (сильно)", "20251231": "31.12.2025 S1C ранок (середньо)"}


def profile(t):
    ys = list(range(0, t.n_lines - 1, 20))
    p = []
    for y in ys:
        x = t.read_lines(y, y + 1)[0, 800:24800]
        p.append(10 * np.log10(np.mean(np.abs(x) ** 2) + 1e-9) if np.mean(x != 0) > 0.99 else np.nan)
    return np.array(ys), np.array(p)


def window(ys, p, mode):
    best, bi = None, None
    k = WIN // 20
    for i in range(0, len(p) - k):
        seg = p[i : i + k]
        if np.isnan(seg).any():
            continue
        v = seg.mean()
        if best is None or (v > best if mode == "max" else v < best):
            best, bi = v, i
    return (int(ys[bi]), int(ys[bi]) + WIN, float(best)) if bi is not None else None


def spec_and_mod(t, y0, y1):
    x = t.read_lines(y0, y1)[:, 800:24800]
    nb = x.shape[1] // N
    seg = x[:, : nb * N].reshape(-1, N)
    seg = seg[np.mean(seg != 0, axis=1) > 0.99]
    S = np.fft.fftshift((np.abs(np.fft.fft(seg * w, axis=1)) ** 2).mean(0))
    acc, n = None, 0
    for r in range(x.shape[0]):
        row = x[r]
        if np.mean(row != 0) < 0.99:
            continue
        pw = np.abs(row) ** 2
        m = pw / (np.convolve(pw, np.ones(2048) / 2048, mode="same") + 1e-9) - 1
        for k in range(0, len(m) - SEG, SEG):
            s = np.abs(np.fft.rfft(m[k : k + SEG] * np.hanning(SEG))) ** 2
            acc = s if acc is None else acc + s
            n += 1
    return S, acc / max(n, 1)


res = []
for safe in sorted((ROOT / "data" / "slc").glob("*.SAFE")):
    date = safe.name.split("_")[5][:8]
    for iw in ("iw1", "iw2", "iw3"):
        t = SlcTiff(next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff")))
        ys, p = profile(t)
        a, b = window(ys, p, "max"), window(ys, p, "min")
        if not a or not b:
            t.close(); continue
        Sa, Ma = spec_and_mod(t, a[0], a[1])
        Sc, Mc = spec_and_mod(t, b[0], b[1])
        t.close()
        r = 10 * np.log10(Sa / Sc)
        inb = np.abs(f) < 20
        base = np.convolve(r, np.ones(201) / 201, mode="same")
        dev = (r - base)[inb]
        ratio = Ma / (Mc + 1e-12)
        pk = [(round(float(fm[i]), 2), round(float(ratio[i]), 1)) for i in np.argsort(-ratio)[:400]
              if 1 < fm[i] < 31 and ratio[i] > 4 * np.median(ratio[max(0, i - 60) : i + 60])][:3]
        row = {"сцена": LABEL[date], "підсмуга": iw, "рівень, дБ (мед/макс/мін)": [round(float(np.nanmedian(p)), 1), round(float(np.nanmax(p)), 1), round(float(np.nanmin(p)), 1)],
               "сильне вікно": a[:2], "надлишок, дБ": round(float(r[inb].mean()), 1),
               "нахил по смузі, дБ": round(float(r[(f > 10) & (f < 20)].mean() - r[(f < -10) & (f > -20)].mean()), 1),
               "макс. вузька лінія, дБ": round(float(dev.max()), 1), "піки модуляції (МГц, S/C)": pk}
        res.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
(ROOT / "data" / "analysis" / "slc").mkdir(parents=True, exist_ok=True)
(ROOT / "data" / "analysis" / "slc" / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
