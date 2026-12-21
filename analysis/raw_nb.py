"""Характер завади по сирих ехо-пакетах RAW: широка (шумоподібна), вузькосмугова (лінія з частотою) чи імпульсна.

Для кожного рядка (імпульсу) вздовж орбіти:
  * E       : підйом «шумового дна» (як в raw_echo.py), дБ над еталоном позиції в бурсті;
  * prom    : найвища спектральна лінія в смузі сигналу над локальним рівнем спектра (дБ) і її частота fpk (МГц від несучої 5,405 ГГц);
  * burst   : відношення мінливості потужності вздовж швидкого часу до очікуваної для гаусового шуму (1,0 = шум; більше = імпульси).
Порогові значення: для гаусового шуму усереднений по ~20 сегментах спектр дає випадкові піки до +3 дБ, тому лінія = prom >= 6 дБ;
імпульсність = burst >= 2.
Припущення, яке НЕ перевірено: частота рахується від центра смуги без дзеркального відображення спектра.

    .venv\\Scripts\\python.exe -I analysis\\raw_nb.py 20261116 20251231
"""
from __future__ import annotations

import datetime as dt
import glob
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import raw_echo as R  # noqa: E402

FS = 64.345            # МГц, частота дискретизації
BW = {"iw1": 56.5, "iw2": 48.3, "iw3": 42.8}
N = 1024
EDGE = 600
LINE_PROM, PULSE = 6.0, 2.0


def _runmean(a: np.ndarray, k: int, axis: int = 1) -> np.ndarray:
    """Ковзне середнє вздовж осі 1 (двовимірний масив), довжина вікна k (непарна), краї продовжені."""
    assert axis == 1 and k % 2 == 1
    h = k // 2
    c = np.cumsum(np.pad(a, ((0, 0), (h, h)), mode="edge"), axis=1, dtype=np.float64)
    c = np.concatenate([np.zeros((a.shape[0], 1)), c], axis=1)
    return ((c[:, k:] - c[:, :-k]) / k).astype(a.dtype)


def line_features(x: np.ndarray, iw: str):
    n = x.shape[0]
    body = x[:, EDGE : EDGE + ((x.shape[1] - 2 * EDGE) // N) * N]
    p = np.abs(body) ** 2
    # імпульсність: блоки по 64 відліки (~1 мкс), прибираємо повільний тренд уздовж дальності
    nb = p.shape[1] // 64
    bp = p[:, : nb * 64].reshape(n, nb, 64).mean(-1)
    r = bp / _runmean(bp, 41, axis=1)
    burst = r[:, 20:-20].std(1) / (1 / np.sqrt(64))
    # спектр
    ns = body.shape[1] // N
    S = np.abs(np.fft.fft(body.reshape(n, ns, N) * np.hanning(N), axis=-1)) ** 2
    S = np.fft.fftshift(S.mean(1), axes=-1)
    sdb = 10 * np.log10(S + 1e-9)
    f = np.fft.fftshift(np.fft.fftfreq(N, 1 / FS))
    base = _runmean(sdb, 129, axis=1)
    d = sdb - base
    band = (np.abs(f) > 0.4) & (np.abs(f) < 0.9 * BW[iw] / 2 - 1.5)  # без постійної складової (0 МГц) і країв смуги
    dd = np.where(band[None, :], d, -99.0)
    k = np.argmax(dd, axis=1)
    return burst.astype(np.float32), dd[np.arange(n), k].astype(np.float32), f[k].astype(np.float32)


def run(date: str):
    import sentinel1decoder as s1

    dat = [x for x in glob.glob(str(ROOT / "data" / "raw_l0" / f"*_{date}T*" / "*vv*.dat")) if not x.endswith(("annot.dat", "index.dat"))][0]
    L0 = s1.Level0File(dat)
    md = L0.packet_metadata
    sm = L0.get_chunks_summary()
    res = {}
    for sw, iw in R.SW.items():
        T, Bu, Pr, Fp, Ch = [], [], [], [], []
        for ci, ch in enumerate(sm.get(f"echo_swath_{sw}", [])):
            x = L0.get_acquisition_chunk_data(ch)
            r = md.xs(ch, level=0)
            t = np.array([R._t_utc(c, f) for c, f in zip(r["Coarse Time"].to_numpy(), r["Fine Time"].to_numpy())])
            b, p, f = line_features(x, iw)
            T.append(t); Bu.append(b); Pr.append(p); Fp.append(f); Ch.append(np.full(len(t), ci))
        res[iw] = (np.concatenate(T), np.concatenate(Bu), np.concatenate(Pr), np.concatenate(Fp))
    return res


def runs(mask: np.ndarray, t: np.ndarray, gap: float = 0.05):
    """Суцільні відрізки, де mask істинна: [(t0, t1, індекси)]."""
    idx = np.flatnonzero(mask)
    out = []
    if not len(idx):
        return out
    s = idx[0]; prev = idx[0]
    for i in idx[1:]:
        if t[i] - t[prev] > gap:
            out.append((s, prev)); s = i
        prev = i
    out.append((s, prev))
    return out


def main() -> None:
    dates = sys.argv[1:] or ["20261116", "20251231"]
    out = ROOT / "data" / "analysis" / "raw"
    for date in dates:
        print(f"\n=== {date}")
        feats = run(date)
        echo = np.load(out / f"echo_{date}.npz")
        save = {}
        for iw, (t, burst, prom, fpk) in feats.items():
            E = np.interp(t, echo[f"{iw}_t"], echo[f"{iw}_E"])
            save.update({f"{iw}_t": t, f"{iw}_E": E, f"{iw}_burst": burst, f"{iw}_prom": prom, f"{iw}_fpk": fpk})
            wide = E >= 6
            line = prom >= LINE_PROM
            pulse = burst >= PULSE
            n = len(t)
            dur = t.max() - t.min()
            print(f"{iw.upper()}: {n} рядків, {dur:.0f} с | широка (E>=6 дБ) {100*wide.mean():.0f}% | лінія (>={LINE_PROM:.0f} дБ) {100*line.mean():.0f}% | "
                  f"імпульсна (>={PULSE:.0f} x шум) {100*pulse.mean():.0f}% | burst медіана {np.median(burst):.2f} (гаусів шум ~ 1,0), макс {burst.max():.1f}")
            hh = lambda v: dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%H:%M:%S.%f")[:10]  # noqa: E731
            for a, b in runs(line, t):
                if b - a < 15:
                    continue
                seg = slice(a, b + 1)
                f = fpk[seg][line[seg]]
                if np.std(f) > 0.5:      # частота не тримається: випадкові піки, не лінія
                    continue
                print(f"   лінія {hh(t[a])}..{hh(t[b])} ({t[b]-t[a]:.2f} с): частота {np.median(f):+.2f} МГц (розкид {np.std(f):.2f}), підйом {np.median(prom[seg]):.1f} дБ, E {np.median(E[seg]):.1f} дБ")
            for a, b in runs(wide, t, gap=0.15):
                if t[b] - t[a] < 0.15:
                    continue
                seg = slice(a, b + 1)
                print(f"   широка {hh(t[a])}..{hh(t[b])} ({t[b]-t[a]:.2f} с): E медіана {np.median(E[seg]):.1f}, макс {E[seg].max():.1f} дБ, burst {np.median(burst[seg]):.2f}")
        np.savez_compressed(out / f"nb_{date}.npz", **save)


if __name__ == "__main__":
    main()
