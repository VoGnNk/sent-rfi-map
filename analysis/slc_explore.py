"""Перший погляд на SLC-підсмугу: потужність по рядках і спектр по дальності вздовж орбіти.

Запуск: .venv\\Scripts\\python.exe -I analysis\\slc_explore.py <папка_SAFE> <iw1|iw2|iw3> <вихідний_png>
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.slc import SlcTiff, load_annotation  # noqa: E402

NFFT = 2048   # відліків у блоці FFT: крок частоти fs/NFFT ≈ 31 кГц
GROUP = 16    # рядків SLC в одній групі для усереднення спектра


def main() -> None:
    safe, iw, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    ann = next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml"))
    tif = next((safe / "measurement").glob(f"*-{iw}-slc-vv-*.tiff"))
    info = load_annotation(ann)
    print(f"{info.swath}: f0={info.radar_freq/1e9:.4f} ГГц fs={info.fs/1e6:.2f} МГц "
          f"BWproc={info.proc_bw_range/1e6:.1f} МГц Tx={info.tx_pulse_len*1e6:.1f} мкс "
          f"PRF={info.prf:.1f} лін={info.n_lines} відл={info.n_samples} "
          f"бурстів={len(info.bursts)} рядків/бурст={info.lines_per_burst} крок az={info.az_dt*1e3:.3f} мс")
    t = SlcTiff(tif)
    print("tiff:", t.n_lines, "x", t.n_samples, "стиснення", t.compression, "біт", t.bits, "смуга рядків", t.rows_per_strip)
    nb = len(info.bursts)
    nf = NFFT // 2
    win = np.hanning(NFFT).astype(np.float32)
    spec_rows, prof = [], []
    for bi in range(nb):
        y0 = bi * info.lines_per_burst
        y1 = min(y0 + info.lines_per_burst, t.n_lines)
        x = t.read_lines(y0, y1)
        first = int(np.max(info.bursts[bi]["first"][info.bursts[bi]["first"] >= 0])) if np.any(info.bursts[bi]["first"] >= 0) else 0
        last = int(np.min(info.bursts[bi]["last"][info.bursts[bi]["last"] >= 0])) if np.any(info.bursts[bi]["last"] >= 0) else t.n_samples
        x = x[:, first:last]
        nblk = x.shape[1] // NFFT
        for g in range(0, x.shape[0] - GROUP + 1, GROUP):
            seg = x[g : g + GROUP, : nblk * NFFT].reshape(GROUP, nblk, NFFT)
            if not np.any(seg):
                continue
            ps = np.fft.fftshift(np.abs(np.fft.fft(seg * win, axis=-1)) ** 2, axes=-1).mean(axis=(0, 1))
            spec_rows.append(ps)
            prof.append((bi, g, float(np.mean(np.abs(seg) ** 2))))
        print(f"бурст {bi+1}/{nb}: рядки {y0}-{y1}, валідні відліки {first}-{last}", flush=True)
    t.close()
    S = 10 * np.log10(np.array(spec_rows) + 1e-9)
    base = np.median(S, axis=0)             # типова форма спектра
    D = S - base[None, :]                   # відхилення від типової форми
    tot = 10 * np.log10(np.array([p[2] for p in prof]) + 1e-9)
    print("потужність по групах рядків, дБ: мін %.1f мед %.1f макс %.1f" % (tot.min(), np.median(tot), tot.max()))
    np.savez_compressed(out.with_suffix(".npz"), S=S, tot=tot, fs=info.fs, nfft=NFFT)
    img = np.clip((D + 3) / 18, 0, 1)       # -3..15 дБ над типовим
    rgb = (np.stack([img, img ** 1.5, 1 - img], -1) * 255).astype(np.uint8)
    Image.fromarray(rgb).resize((rgb.shape[1] // 2, rgb.shape[0] * 2), Image.NEAREST).save(out)
    print("збережено", out)


if __name__ == "__main__":
    main()
