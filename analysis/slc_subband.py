"""Надлишок підлоги по піддіапазонах спектра (8 піддіапазонів у смузі підсмуги): чутливий до вузькосмугових завад.

Для кожного рядка й піддіапазону: 10-й перцентиль потужності сегментів по 1024 відліки (темні місця), потім як у slc_full.py:
еталон по позиції в бурсті (20-й перцентиль по бурстах), надлишок E_k, згладжування по азимуту. Ec = max(E широкої смуги, max_k E_k).
Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_subband.py   (потрібен попередній slc_full.py)"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff, load_annotation  # noqa: E402

OUT = ROOT / "data" / "analysis" / "slc"
SEGN, NB = 1024, 8


def valid_cols(info):
    f = np.concatenate([b["first"][b["first"] >= 0] for b in info.bursts])
    l = np.concatenate([b["last"][b["last"] >= 0] for b in info.bursts])
    return int(f.max()) + 40, int(l.min()) - 40


def smooth_az(E, k=9):
    out = E.copy()
    h = k // 2
    for i in range(h, len(E) - h):
        w = E[i - h : i + h + 1]
        if np.isfinite(w).sum() >= h + 1:
            out[i] = np.nanmedian(w)
    return out


def main():
    for safe in sorted((ROOT / "data" / "slc").glob("*.SAFE")):
        date = safe.name.split("_")[5][:8]
        for iw in ("iw1", "iw2", "iw3"):
            info = load_annotation(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
            t = SlcTiff(next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff")))
            c0, c1 = valid_cols(info)
            nseg = (c1 - c0) // SEGN
            f = np.fft.fftfreq(SEGN, 1 / info.fs) / 1e6
            half = info.proc_bw_range / 2e6 * 0.9
            edges = np.linspace(-half, half, NB + 1)
            masks = [(f >= edges[k]) & (f < edges[k + 1]) for k in range(NB)]
            w = np.hanning(SEGN).astype(np.float32)
            n = t.n_lines
            L = np.full((n, NB), np.nan, np.float32)
            for y in range(0, n, 200):
                x = t.read_lines(y, min(y + 200, n))[:, c0 : c0 + nseg * SEGN]
                ok = (x != 0).mean(1) > 0.9
                seg = x.reshape(x.shape[0], nseg, SEGN)
                P = np.abs(np.fft.fft(seg * w, axis=-1)) ** 2
                bands = np.stack([P[..., m].mean(-1) for m in masks], -1)  # (lines, nseg, NB)
                db = 10 * np.log10(bands + 1e-9)
                fl = np.percentile(db, 10, axis=1)                         # (lines, NB)
                L[y : y + x.shape[0]] = np.where(ok[:, None], fl, np.nan)
            t.close()
            lpb = info.lines_per_burst
            nbur = int(np.ceil(n / lpb))
            Es = np.full((n, NB), np.nan, np.float32)
            for k in range(NB):
                pad = np.full(nbur * lpb, np.nan, np.float32)
                pad[:n] = L[:, k]
                M = pad.reshape(nbur, lpb)
                B = np.nanpercentile(M, 20, axis=0)
                Es[:, k] = smooth_az((M - B[None, :]).reshape(-1)[:n])
            Emax = np.nanmax(Es, axis=1)
            z = dict(np.load(OUT / f"{date}_{iw}.npz"))
            z["Esub"], z["Emax"] = Es, Emax
            z["Ec"] = np.fmax(z["E"], Emax)
            np.savez_compressed(OUT / f"{date}_{iw}.npz", **z)
            fin = np.isfinite(z["Ec"])
            print(date, iw, "E макс %.1f -> Ec макс %.1f; частка рядків >4 дБ: E %.2f, Ec %.2f" % (
                np.nanmax(z["E"]), np.nanmax(z["Ec"]), np.mean(z["E"][fin] > 4), np.mean(z["Ec"][fin] > 4)), flush=True)


if __name__ == "__main__":
    main()
