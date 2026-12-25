"""Тип завади за сирими даними Sentinel-1 (RAW): спектрограма всередині окремих ехо-рядків.

Кожен рядок це ≈ 0,35-0,45 мс безперервного запису приймача. Короткочасний спектр (вікно 256 відліків, крок 64) показує форму сигналу:
  cw     рівна лінія: одна частота стоїть понад половину рядка;
  sweep  частота безперервно біжить (зигзаг, пилка): передавач з лінійною розгорткою;
  pulse  окремий імпульс 5-120 мкс (часто з внутрішньою розгорткою), решта рядка чиста: так випромінює імпульсний радар;
  noise  підлога піднята щонайменше на 6 дБ, але чіткої структури нема: шумоподібна широкосмугова завада або багато слабких сигналів.
Лінійні сліди з нахилом власного імпульсу Sentinel-1 це відлуння яскравих цілей самого супутника, їх відкидаємо.
Частоти абсолютні: 5405 МГц + зсув; дискретизація та знак осі звірені з метаданими й калібрувальним імпульсом (analysis/raw_freqcheck.py).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

F0 = 5405.0
SWATHS = {10: "iw1", 11: "iw2", 12: "iw3"}
CUT, WIN, HOP = 600, 256, 64
SNR_DB = 13.0
NOISE_DB = 6.0


def _stft(x: np.ndarray) -> np.ndarray:
    """(рядки, відліки) -> потужність (рядки, кадри, частоти), частоти за зростанням."""
    n = (x.shape[1] - WIN) // HOP + 1
    ix = np.arange(n)[:, None] * HOP + np.arange(WIN)[None, :]
    seg = x[:, ix] * np.hanning(WIN).astype(np.float32)
    return (np.abs(np.fft.fftshift(np.fft.fft(seg, axis=-1), axes=-1)) ** 2).astype(np.float32)


def _runs(mask: np.ndarray, gap: int = 1):
    ix = np.flatnonzero(mask)
    if not len(ix):
        return []
    cut = np.flatnonzero(np.diff(ix) > gap + 1)
    return list(zip(ix[np.r_[0, cut + 1]], ix[np.r_[cut, len(ix) - 1]]))


def classify_line(snr: np.ndarray, f: np.ndarray, dt: float, k_own: float) -> dict:
    """snr: (кадри, частоти) у дБ над місцевим рівнем; f: МГц від центру; dt: крок кадрів, мкс; k_own: нахил власного імпульсу, МГц/мкс."""
    nt = snr.shape[0]
    hot = snr > SNR_DB
    out: dict = {"cw": [], "sweep": None, "pulse": []}
    occ = hot.mean(0)
    cwbin = occ > 0.5
    for a, b in _runs(cwbin):
        if b - a <= 6:
            k = a + int(np.argmax(snr[:, a : b + 1].mean(0)))
            w = 10 ** (snr[:, max(k - 2, 0) : k + 3].mean(0) / 10)
            out["cw"].append((float((f[max(k - 2, 0) : k + 3] * w).sum() / w.sum()), float(snr[:, k].mean())))
    grow = np.convolve(cwbin, np.ones(7), "same") > 0
    rest = np.where(grow[None, :], -99.0, snr)
    k = rest.argmax(1)
    s = rest[np.arange(nt), k]
    fr = f[k]
    on = s > SNR_DB
    # лінійні шматки сліду: по 8 кадрів
    slopes, at = [], []
    B = 8
    tt = np.arange(B) * dt
    for i in range(0, nt - B, 4):
        m = on[i : i + B]
        if m.sum() < 6:
            continue
        p = np.polyfit(tt[m], fr[i : i + B][m], 1)
        if np.sqrt(np.mean((np.polyval(p, tt[m]) - fr[i : i + B][m]) ** 2)) < 0.3 and abs(p[0]) > 0.02:
            if abs(p[0] - k_own) > 0.1 * abs(k_own):
                slopes.append(p[0]); at.append(i)
    slopes = np.array(slopes)
    span = float(np.ptp(np.percentile(fr[on], [3, 97]))) if on.sum() > 10 else 0.0
    out["on"] = float(on.mean())
    # Розгортка: чіткий слід у чверті шматків, АБО кілька прямих відрізків з чужим нахилом (слабка), АБО майже всі кадри мають вузький пік,
    # що стрибає по всій смузі (багато розгорток накладено, найсильніша весь час інша). У чистому шумі таких кадрів менш ніж 3%.
    strict = on.mean() > 0.45 and len(slopes) >= 0.25 * (nt // 4) and span > 3
    if strict or (span > 10 and (len(slopes) >= 5 or on.mean() > 0.45)):
        up, dn = slopes[slopes > 0], slopes[slopes < 0]
        # період: автокореляція частоти сліду
        g = np.where(on, fr, np.nan); g = g - np.nanmean(g); ok = np.isfinite(g); g0 = np.where(ok, g, 0)
        per = None; best = 0.6
        prev = None
        ac = []
        for L in range(4, int(nt * 0.7)):
            m = ok[:-L] & ok[L:]
            ac.append((g0[:-L][m] * g0[L:][m]).sum() / max(np.sqrt((g0[:-L][m] ** 2).sum() * (g0[L:][m] ** 2).sum()), 1e-9) if m.sum() > 20 else 0)
        ac = np.array(ac)
        neg = np.flatnonzero(ac < 0)
        if len(neg):
            j = neg[0] + int(np.argmax(ac[neg[0] :]))
            if ac[j] > best:
                per = (j + 4) * dt
        lo, hi = np.percentile(fr[on], [3, 97])
        out["sweep"] = dict(up=float(np.median(up)) if len(up) > 1 else None, down=float(np.median(dn)) if len(dn) > 1 else None,
                            lo=float(lo), hi=float(hi), period=per, snr=float(np.median(s[on])), many=bool(not strict and on.mean() > 0.45))
    elif on.mean() < 0.45:
        for a, b in _runs(on):
            d = (b - a + 1) * dt
            if not 5 <= d <= 120 or np.median(s[a : b + 1]) < 20:
                continue
            m = on[a : b + 1]; t = np.arange(b - a + 1) * dt
            p = np.polyfit(t[m], fr[a : b + 1][m], 1) if m.sum() > 3 else (0, 0)
            r = np.sqrt(np.mean((np.polyval(p, t[m]) - fr[a : b + 1][m]) ** 2))
            e0, e1 = np.polyval(p, t[0]), np.polyval(p, t[-1])
            if max(abs(e0), abs(e1)) > f[-1] - 2:   # починається чи зникає на краю смуги: це шматок ширшої розгортки, а не імпульс
                continue
            if r < 0.6 and abs(p[0] - k_own) > 0.1 * abs(k_own):
                out["pulse"].append(dict(dur=float(d), k=float(p[0]), f=float(np.median(fr[a : b + 1][m])), snr=float(np.median(s[a : b + 1]))))
    return out


def scene_signals(dat: Path, echo: dict, step: int = 8, n_examples: int = 2) -> dict:
    """Класи завад по кожному step-му ехо-рядку. echo: ознаки raw_echo_features тієї ж сцени (рівень E та час)."""
    import sentinel1decoder as s1

    from .features import read_chunk

    L0 = s1.Level0File(str(dat))
    md = L0.packet_metadata
    sm = L0.get_chunks_summary()
    tracks, rows, ex = [], [], {"cw": [], "sweep": [], "pulse": [], "noise": []}
    for sw, iw in SWATHS.items():
        if f"{iw}_t" not in echo:
            continue
        te, Ee = np.asarray(echo[f"{iw}_t"], np.float64), np.nan_to_num(np.asarray(echo[f"{iw}_E"], np.float64))
        off = 0
        for ch in sm.get(f"echo_swath_{sw}", []):
            r = md.xs(ch, level=0); q = r.iloc[0]; n = len(r)
            fs = s1.utilities.range_dec_to_sample_rate(q["Range Decimation"]) / 1e6
            k_own = float(q["Tx Ramp Rate"]) / 1e12
            half = abs(float(q["Tx Pulse Start Frequency"])) / 1e6 - 1.0
            x = read_chunk(L0, ch)
            if x is None:   # той самий блок пропущено і в raw_echo_features, тож номери рядків збігаються
                continue
            x = np.asarray(x)[:, CUT:-CUT].astype(np.complex64)
            sel = np.arange(0, n, step)
            f = np.fft.fftshift(np.fft.fftfreq(WIN, 1 / fs)); band = np.abs(f) < half
            dt = HOP / fs
            for i0 in range(0, len(sel), 24):
                part = sel[i0 : i0 + 24]
                P = _stft(x[part])[:, :, band]
                shape = np.median(P, axis=(0, 1)); shape = np.convolve(np.pad(shape, 15, mode="edge"), np.ones(31) / 31, "valid")
                Q = P / np.maximum(shape, 1e-9)
                Q = 10 * np.log10(Q / np.maximum(np.median(Q, axis=2, keepdims=True), 1e-9) + 1e-9)
                a = np.argsort(Q, axis=2)[:, :, -3:][:, :, ::-1]   # три найсильніші частоти кадру: щоб перерахувати класи без файлу
                tracks.append((iw, off + part, a.astype(np.uint8), np.clip(np.take_along_axis(Q, a, 2) * 4, 0, 255).astype(np.uint8)))
                for j, ln in enumerate(part):
                    c = classify_line(Q[j], f[band], dt, k_own); E = Ee[off + ln]
                    kinds = [k for k in ("cw", "sweep", "pulse") if c[k]]
                    if not kinds and E >= NOISE_DB:
                        kinds = ["noise"]
                    rows.append(dict(t=float(te[off + ln]), iw=iw, E=float(E), kinds=kinds, **{k: c[k] for k in ("cw", "sweep", "pulse")}))
                    for k in kinds:
                        sc = E - 60 * c["on"] if k == "noise" else c["sweep"]["snr"] if k == "sweep" else c["cw"][0][1] if k == "cw" else c["pulse"][0]["snr"]
                        if k == "cw" and "sweep" in kinds: sc -= 30
                        lst = ex[k]
                        if len(lst) < n_examples or sc > lst[-1][0]:
                            db = 10 * np.log10(P[j] + 1e-9)
                            lst.append((sc, dict(iw=iw, t=float(te[off + ln]), E=float(E), f0=float(F0 + f[band][0]), f1=float(F0 + f[band][-1]),
                                                 us=float(P.shape[1] * dt), img=db.T[::-1].astype(np.float32), info=c)))
                            lst.sort(key=lambda a: -a[0]); del lst[n_examples:]
            off += n
    return {"rows": rows, "tracks": tracks, "examples": {k: [e for _, e in v] for k, v in ex.items()}}
