"""Повний аналіз усіх SLC-сцен і підсмуг: профіль «підлоги» по рядках, вікна сильної/чистої завади, спектр (лише темні сегменти).

Підлога L(y): 10-й перцентиль (дБ) потужності блоків по 256 відліків уздовж рядка. Темні блоки (море, тіні) лежать біля рівня шуму,
тому завада, що додає потужність, піднімає їх незалежно від поверхні. Еталон B(p): 20-й перцентиль L по бурстах для кожної
позиції p у бурсті (прибирає вплив діаграми спрямованості вздовж азимуту). Перевищення E = L - B.

Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_full.py
Вихід: data/analysis/slc/<дата>_<iw>.npz, summary_full.json
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff, load_annotation  # noqa: E402

OUT = ROOT / "data" / "analysis" / "slc"
BLK, SEGN, WIN = 256, 1024, 600
LABEL = {"20251108": "08.11.2025 S1A вечір (спокійно)", "20251231": "31.12.2025 S1C ранок (середньо)",
         "20261108": "08.11.2026 S1C ранок (сильно)", "20261116": "16.11.2026 S1C вечір (сильно)"}


def valid_cols(info):
    f = np.concatenate([b["first"][b["first"] >= 0] for b in info.bursts])
    l = np.concatenate([b["last"][b["last"] >= 0] for b in info.bursts])
    return int(f.max()) + 40, int(l.min()) - 40


def floor_profile(t, info, c0, c1):
    n = t.n_lines
    L = np.full(n, np.nan, np.float32)
    nb = (c1 - c0) // BLK
    for y in range(0, n, 300):
        x = t.read_lines(y, min(y + 300, n))[:, c0 : c0 + nb * BLK]
        ok = (x != 0).mean(1) > 0.9
        p = (np.abs(x) ** 2).reshape(x.shape[0], nb, BLK).mean(-1)
        db = 10 * np.log10(p + 1e-9)
        L[y : y + x.shape[0]] = np.where(ok, np.percentile(db, 10, axis=1), np.nan)
    return L


def excess(L, lpb):
    n = len(L)
    nbur = int(np.ceil(n / lpb))
    pad = np.full(nbur * lpb, np.nan, np.float32)
    pad[:n] = L
    M = pad.reshape(nbur, lpb)
    B = np.nanpercentile(M, 20, axis=0)
    E = (M - B[None, :]).reshape(-1)[:n]
    # згладжування вздовж азимуту: ковзна медіана 9 рядків
    Es = E.copy()
    for i in range(4, n - 4):
        w = E[i - 4 : i + 5]
        if np.isfinite(w).sum() >= 5:
            Es[i] = np.nanmedian(w)
    return Es, np.tile(B, nbur)[:n]


def windows(E):
    k = WIN
    best = (None, -1e9), (None, 1e9)
    for y in range(0, len(E) - k, 20):
        seg = E[y : y + k]
        if np.isfinite(seg).mean() < 0.95:
            continue
        v = float(np.nanmean(seg))
        if v > best[0][1]:
            best = (y, v), best[1]
        if v < best[1][1]:
            best = best[0], (y, v)
    return best[0][0], best[0][1], best[1][0], best[1][1]


def dark_spectrum(t, y0, y1, c0, c1):
    x = t.read_lines(y0, y1)[:, c0:c1]
    nb = x.shape[1] // SEGN
    seg = x[:, : nb * SEGN].reshape(-1, SEGN)
    ok = (seg != 0).mean(1) > 0.99
    seg = seg[ok]
    pw = (np.abs(seg) ** 2).mean(1)
    # лише темні сегменти свого рядка: рядок = nb сегментів поспіль
    pw2 = pw.reshape(-1, nb) if len(pw) % nb == 0 else None
    if pw2 is None:
        thr = np.percentile(pw, 30)
        sel = pw <= thr
    else:
        thr = np.percentile(pw2, 30, axis=1, keepdims=True)
        sel = (pw2 <= thr).reshape(-1)
    w = np.hanning(SEGN).astype(np.float32)
    return np.fft.fftshift((np.abs(np.fft.fft(seg[sel] * w, axis=1)) ** 2).mean(0)), int(sel.sum())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for safe in sorted((ROOT / "data" / "slc").glob("*.SAFE")):
        date = safe.name.split("_")[5][:8]
        for iw in ("iw1", "iw2", "iw3"):
            info = load_annotation(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
            t = SlcTiff(next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff")))
            c0, c1 = valid_cols(info)
            L = floor_profile(t, info, c0, c1)
            E, B = excess(L, info.lines_per_burst)
            ya, va, yc, vc = windows(E)
            Sa, na = dark_spectrum(t, ya, ya + WIN, c0, c1)
            Sc, nc = dark_spectrum(t, yc, yc + WIN, c0, c1)
            t.close()
            f = np.fft.fftshift(np.fft.fftfreq(SEGN, 1 / info.fs)) / 1e6
            r = 10 * np.log10(Sa / Sc)
            half = info.proc_bw_range / 2e6 * 0.9
            inb = np.abs(f) < half
            smooth = np.convolve(r, np.ones(15) / 15, mode="same")
            dev = (r - smooth)[inb]
            np.savez_compressed(OUT / f"{date}_{iw}.npz", L=L, E=E, B=B, c0=c0, c1=c1, lpb=info.lines_per_burst, f=f, ratio=r)
            fin = np.isfinite(E)
            row = {"сцена": LABEL[date], "підсмуга": iw, "смуга МГц": round(info.proc_bw_range / 1e6, 1),
                   "E макс дБ": round(float(np.nanmax(E)), 1), "частка рядків E>3": round(float(np.mean(E[fin] > 3)), 3),
                   "сильне вікно": [ya, ya + WIN], "E у ньому": round(va, 1), "чисте вікно": [yc, yc + WIN],
                   "надлишок спектра дБ": round(float(r[inb].mean()), 1),
                   "нахил по смузі дБ": round(float(r[inb & (f > half * 0.5)].mean() - r[inb & (f < -half * 0.5)].mean()), 1),
                   "розкид по смузі дБ": round(float(r[inb].std()), 1), "найвужча лінія над тлом дБ": round(float(dev.max()), 1),
                   "сегментів": [na, nc]}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    (OUT / "summary_full.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
