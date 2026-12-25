"""Перевірка частотної осі RAW: дискретизація кожної підсмуги за метаданими, знак частоти за калібрувальним імпульсом передавача, будова вузьких ліній.
    .venv\\Scripts\\python.exe -X utf8 analysis\\raw_freqcheck.py <файл .dat>"""
import sys
import numpy as np, sentinel1decoder as s1
L0 = s1.Level0File(sys.argv[1]); md = L0.packet_metadata; sm = L0.get_chunks_summary()
print({k: len(v) for k, v in sm.items()})
fs = {}
for sw, iw in ((10, "iw1"), (11, "iw2"), (12, "iw3")):
    ch = sm[f"echo_swath_{sw}"][3]; r = md.xs(ch, level=0); q = r.iloc[0]
    dec = q["Range Decimation"]; f = s1.utilities.range_dec_to_sample_rate(dec) / 1e6; fs[iw] = f
    print(iw, "код", dec, "fs %.3f МГц" % f, "TXPRR %.4g" % q["Tx Ramp Rate"], "TXPSF %.4g" % q["Tx Pulse Start Frequency"], "TXPL %.2f мкс" % (q["Tx Pulse Length"] * 1e6), "PRI %.1f мкс" % (q["PRI"] * 1e6), "відліків", 2 * q["Number of Quads"])
for key in sm:
    if "cal" in key and sm[key]:
        ch = sm[key][0]; r = md.xs(ch, level=0); q = r.iloc[0]
        try:
            x = np.asarray(L0.get_acquisition_chunk_data(ch)); 
        except Exception as e: print(key, "ERR", e); continue
        f = s1.utilities.range_dec_to_sample_rate(q["Range Decimation"]) / 1e6
        i = np.argmax((np.abs(x) ** 2).mean(1)); p = x[i]; pw = np.abs(p) ** 2
        thr = pw.max() * .25; ix = np.flatnonzero(np.convolve(pw, np.ones(32) / 32, "same") > thr)
        if len(ix) < 200: continue
        seg = p[ix[0] + 50: ix[-1] - 50]; ph = np.unwrap(np.angle(seg)); t = np.arange(len(seg)) / f
        c = np.polyfit(t, ph / (2 * np.pi), 2)
        print(key, "сигнал", q.get("Signal Type"), "нахил у даних %+.4f МГц/мкс" % (2 * c[0]), "з метаданих %+.4f" % (q["Tx Ramp Rate"] / 1e12), "fs %.2f" % f)
