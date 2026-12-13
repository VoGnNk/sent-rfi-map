"""Аналіз шумових пакетів RAW (передавач вимкнений): потужність, відносно базового шуму, вузькосмугові піки (частота).

Кожне шумове вимірювання це 8 імпульсів з вимкненим передавачем: поверхні в ньому нема, лише шум приладу + стороннє випромінювання.
Базовий шум підсмуги = медіана трьох найменших потужностей цієї підсмуги в сцені. Частота піка = зсув від 5,405 ГГц
(припущення: базова смуга центрована на несучій; інверсію спектра не перевіряли).

Запуск: .venv\\Scripts\\python.exe -I analysis\\raw_noise.py
Вихід: data/analysis/raw/noise.json і таблиця у консоль
"""
from __future__ import annotations
import datetime as dt
import glob, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
import sentinel1decoder as s1

FS = 64.345e6
NF = 8192
GPS0 = dt.datetime(1980, 1, 6)
SW = {10: "IW1", 11: "IW2", 12: "IW3"}


def utc(c, fn):
    return GPS0 + dt.timedelta(seconds=float(c) + float(fn) - 18)


def peaks(S, f, k=3):
    db = 10 * np.log10(S + 1e-9)
    med = np.convolve(db, np.ones(401) / 401, mode="same")
    d = db - med
    inb = np.abs(f) < 20
    idx = [i for i in np.argsort(-d) if inb[i]]
    out = []
    for i in idx:
        if all(abs(f[i] - o[0]) > 0.5 for o in out) and d[i] > 6:
            out.append((round(float(f[i]), 3), round(float(d[i]), 1)))
        if len(out) >= k:
            break
    return out


def main():
    rows = []
    for fn in sorted(glob.glob(str(ROOT / "data" / "raw_l0" / "*" / "*-vv-*.dat"))):
        if fn.endswith(("annot.dat", "index.dat")):
            continue
        name = Path(fn).parent.name
        date = name.split("_")[5][:8]
        L = s1.Level0File(fn)
        md = L.packet_metadata
        sm = L.get_chunks_summary()
        f = np.fft.fftshift(np.fft.fftfreq(NF, 1 / FS)) / 1e6
        scene = []
        for sw, iw in SW.items():
            for ch in sm.get(f"noise_swath_{sw}", []):
                x = L.get_acquisition_chunk_data(ch)
                n = x.shape[1] // NF
                seg = x[:, : n * NF].reshape(-1, NF)
                S = np.fft.fftshift((np.abs(np.fft.fft(seg * np.hanning(NF), axis=1)) ** 2).mean(0))
                r = md.xs(ch, level=0)
                scene.append({"scene": name, "date": date, "iw": iw, "t": utc(r["Coarse Time"].iloc[0], r["Fine Time"].iloc[0]).strftime("%H:%M:%S.%f")[:10],
                              "P_dB": round(float(10 * np.log10((np.abs(x) ** 2).mean())), 1), "peaks": peaks(S, f)})
        for iw in SW.values():
            ps = sorted(s["P_dB"] for s in scene if s["iw"] == iw)
            base = float(np.median(ps[:3])) if len(ps) >= 3 else float("nan")
            for s in scene:
                if s["iw"] == iw:
                    s["excess_dB"] = round(s["P_dB"] - base, 1)
        rows += scene
    out = ROOT / "data" / "analysis" / "raw"
    out.mkdir(parents=True, exist_ok=True)
    (out / "noise.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in rows:
        print(s["date"], s["iw"], s["t"], "P %5.1f  над базою %+5.1f дБ" % (s["P_dB"], s["excess_dB"]), "піки:", s["peaks"])


if __name__ == "__main__":
    main()
