"""Перевірка гіпотези: чи вистачає сирих ехо-пакетів RAW, щоб міряти рівень завади по рядках без SLC.

Для кожного ехо-рядка RAW (кожен імпульс = рядок у часі вздовж орбіти): «підлога» L = 10-й перцентиль потужності блоків по 256 відліків
уздовж швидкого часу (найтемніші місця рядка). Еталон B(p) = 20-й перцентиль L між бурстами тієї ж підсмуги для позиції p у бурсті.
Перевищення E = L - B, згладжене. Те саме робить мірa SLC (src/rfi_probe/features.py), тож можна порівняти їх у ті самі моменти часу.

    .venv\\Scripts\\python.exe -I analysis\\raw_echo.py 20261116 20251231
Результат: data/analysis/raw/echo_<дата>.npz і підсумок у консоль.
"""
from __future__ import annotations

import datetime as dt
import glob
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
GPS0 = dt.datetime(1980, 1, 6)
LEAP = 18
BLK = 256
EDGE = 600          # відліки з країв швидкого часу не беремо (там сигнал передавача й краї вікна)
SW = {10: "iw1", 11: "iw2", 12: "iw3"}


def _t_utc(coarse, fine) -> float:
    """Секунди від 1970 (UTC) для зручних порівнянь."""
    return (GPS0 - dt.datetime(1970, 1, 1)).total_seconds() + float(coarse) + float(fine) - LEAP


def smooth(a: np.ndarray, k: int) -> np.ndarray:
    out = a.copy()
    h = k // 2
    for i in range(h, len(a) - h):
        w = a[i - h : i + h + 1]
        if np.isfinite(w).sum() > h:
            out[i] = np.nanmedian(w)
    return out


def raw_floor(dat: Path):
    """Повертає {iw: (t[n], L[n], burst[n], pos[n])} для всіх ехо-рядків підсмуги."""
    import sentinel1decoder as s1

    L0 = s1.Level0File(str(dat))
    md = L0.packet_metadata
    sm = L0.get_chunks_summary()
    out: dict[str, list] = {}
    for sw, iw in SW.items():
        key = f"echo_swath_{sw}"
        ts, Ls, bs, ps = [], [], [], []
        for b, ch in enumerate(sm.get(key, [])):
            x = L0.get_acquisition_chunk_data(ch)
            r = md.xs(ch, level=0) if md.index.nlevels > 1 else md.loc[[ch]]
            n = x.shape[0]
            core = x[:, EDGE : EDGE + ((x.shape[1] - 2 * EDGE) // BLK) * BLK]
            p = (np.abs(core) ** 2).reshape(n, -1, BLK).mean(-1)
            L = np.percentile(10 * np.log10(p + 1e-9), 10, axis=1)
            t = np.array([_t_utc(c, f) for c, f in zip(r["Coarse Time"].to_numpy(), r["Fine Time"].to_numpy())])
            ts.append(t); Ls.append(L.astype(np.float32)); bs.append(np.full(n, b)); ps.append(np.arange(n))
        if ts:
            out[iw] = (np.concatenate(ts), np.concatenate(Ls), np.concatenate(bs), np.concatenate(ps))
    return out


def excess(t, L, b, p, smooth_k=27):
    """E = L - B(p): еталон за позицією в бурсті (20-й перцентиль між бурстами)."""
    nb = int(b.max()) + 1
    plen = int(p.max()) + 1
    M = np.full((nb, plen), np.nan, np.float32)
    for k in range(nb):
        m = b == k
        M[k, p[m]] = L[m]
    with np.errstate(all="ignore"):
        B = np.nanpercentile(M, 20, axis=0)
    E = L - B[p]
    return smooth(E, smooth_k)


def slc_series(date: str, iw: str):
    """Час (с від 1970, UTC) і міра SLC (Ec) для кожного рядка підсмуги."""
    from rfi_probe.slc import load_annotation

    safe = next((ROOT / "data" / "slc").glob(f"*_{date}T*.SAFE"))
    info = load_annotation(next((safe / "annotation").glob(f"*-{iw}-slc-vv-*.xml")))
    z = np.load(ROOT / "data" / "analysis" / "slc" / f"{date}_{iw}.npz")
    E = z["Ec"] if "Ec" in z.files else z["E"]
    lpb = info.lines_per_burst
    t = np.full(len(E), np.nan)
    for bi, bu in enumerate(info.bursts):
        t0 = dt.datetime.fromisoformat(bu["time"]).replace(tzinfo=dt.timezone.utc).timestamp()
        n = min(lpb, len(E) - bi * lpb)
        if n <= 0:
            break
        t[bi * lpb : bi * lpb + n] = t0 + np.arange(n) * info.az_dt
    return t, E


def main() -> None:
    dates = sys.argv[1:] or ["20261116", "20251231"]
    outdir = ROOT / "data" / "analysis" / "raw"
    for date in dates:
        dat = [x for x in glob.glob(str(ROOT / "data" / "raw_l0" / f"*_{date}T*" / "*vv*.dat")) if not x.endswith(("annot.dat", "index.dat"))]
        if not dat:
            print(date, ": RAW .dat нема"); continue
        print(f"\n=== {date}: {Path(dat[0]).parent.name[:40]}")
        series = raw_floor(Path(dat[0]))
        save = {}
        for iw, (t, L, b, p) in series.items():
            E = excess(t, L, b, p)
            save[f"{iw}_t"] = t; save[f"{iw}_E"] = E; save[f"{iw}_L"] = L
            ts, Es = slc_series(date, iw)
            grid = np.arange(max(t.min(), np.nanmin(ts)), min(t.max(), np.nanmax(ts)), 0.02)
            ok = np.isfinite(ts) & np.isfinite(Es)
            a = np.interp(grid, t, E)
            c = np.interp(grid, ts[ok], Es[ok])
            m = np.isfinite(a) & np.isfinite(c)
            r = np.corrcoef(a[m], c[m])[0, 1] if m.sum() > 10 else float("nan")
            both = ((a > 3) & (c > 3)).sum(); sl = (c > 3).sum(); rw = (a > 3).sum()
            print(f"{iw.upper()}: рядків RAW {len(t)}, UTC {dt.datetime.fromtimestamp(t.min(), dt.timezone.utc):%H:%M:%S}..{dt.datetime.fromtimestamp(t.max(), dt.timezone.utc):%H:%M:%S} | "
                  f"RAW E: середнє {np.nanmean(E):.1f}, макс {np.nanmax(E):.1f} дБ | SLC Ec: середнє {np.nanmean(c[m]):.1f}, макс {np.nanmax(c[m]):.1f} | "
                  f"кореляція {r:+.2f} | >3 дБ: RAW {rw / 50:.1f} с, SLC {sl / 50:.1f} с, обидва {both / 50:.1f} с")
        np.savez_compressed(outdir / f"echo_{date}.npz", **save)


if __name__ == "__main__":
    main()
