"""Готує для сайту дані повної аналітики точки (міст, saky, novorossiysk): сигнали RAW по кожній сцені, зведення, ночі ударів, перевірку «удар проти звичайного дня».

    .venv\\Scripts\\python.exe -X utf8 analysis\\export_site.py kerch_bridge
Вхід:  data/analysis/raw/echo/*.npz, data/analysis/raw/signals/*.json (signals_collect.py), analysis/events_checked.csv, data/telegram/events.csv
Вихід: web/public/data/raw/<точка>/<дата>.json, .../summary.json, web/public/data/strikes/<точка>.json
"""
from __future__ import annotations
import base64, collections, csv, datetime as dt, json, re, shutil, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "web/public/data"
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import ground
loc = sys.argv[1] if len(sys.argv) > 1 else "kerch_bridge"
BR = loc == "kerch_bridge"   # міст лишається у старих папках
SIG = ROOT / "data/analysis/raw/signals" / ("" if BR else loc); ECHO = ROOT / "data/analysis/raw/echo" / ("" if BR else loc)
FS = {"iw1": 64.345, "iw2": 54.596, "iw3": 46.918}
KINDS = ("noise", "sweep", "cw", "pulse")
F0, BIN = 5405.0, 0.1

# 1. Один детектор для всіх знімків: числа, пораховані за RAW, були лише для частини сцен і псували порівняння в часі.
ip = D / "images" / loc / "index.json"
idx = json.loads(ip.read_text(encoding="utf-8")); fixed = 0
for it in idx["items"]:
    if it.get("detector") == "raw" and "window_old" in it:
        it["window_raw"], it["window"] = it["window"], it.pop("window_old"); it["detector_raw"] = it.pop("detector"); fixed += 1
if fixed:
    ip.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
print("вирівняно чисел GRD:", fixed)
meta = {i["start"][:10].replace("-", ""): i for i in idx["items"]}
out = D / "raw" / loc; out.mkdir(parents=True, exist_ok=True)

# 2. Сцени
summary, allcw = [], []
profiles = ground.load(SIG)
no_ref = []
def line_events(z, t0):
    """Сталі частоти за всіма ехо-рядками (кожен імпульс, а не кожен 16-й): виступ >= 6 дБ, щонайменше 15 рядків, частота стоїть."""
    ev, nl, tot = [], 0, 0
    for iw in FS:
        if f"{iw}_t" not in z.files: continue
        t = z[f"{iw}_t"].astype(float) - t0; pr = z[f"{iw}_prom"].astype(float); tot += len(t)
        f = z[f"{iw}_fpk"].astype(float) * (1 if "fs_ok" in z.files else FS[iw] / 64.345)  # старі файли: виправлення дискретизації
        ix = np.flatnonzero(pr >= 6)
        if not len(ix): continue
        cut = np.flatnonzero(np.diff(t[ix]) > .05)
        for a, b in zip(ix[np.r_[0, cut + 1]], ix[np.r_[cut, len(ix) - 1]]):
            if b - a < 15: continue
            g = slice(a, b + 1); ff = f[g][pr[g] >= 6]
            if ff.std() > .5 or abs(np.median(ff)) < .6: continue
            ev.append((t[a], t[b] - t[a], F0 + float(ff.mean()), float(np.median(pr[g])), iw)); nl += int(b - a + 1)
    return ev, nl / max(tot, 1)
HALF = {"iw1": 27.25, "iw2": 23.15, "iw3": 20.4}   # півширина смуги, у якій signals.py шукав піки (свіп супутника / 2 - 1 МГц)
WF0, WF1, WDF, WDT = 5377.5, 5432.5, 0.5, 0.1
def waterfall(z, tr, t0, dur, lev):
    """Час x частота, дБ над нормою. Середнє рядка дорівнює рівню E, розподіл за частотою беремо з трьох найсильніших піків кожного кадру.
    Повертає байти: 0-250 це дБ x 5, 255 означає, що супутник цю частоту тоді не слухав."""
    nt, nf = int(dur / WDT) + 1, int((WF1 - WF0) / WDF); S, N = np.zeros((nt, nf)), np.zeros((nt, nf))
    for key in (k[:-3] for k in tr.files if k.endswith("_ln")):
        iw = key.split("_")[1]; fs = FS[iw]
        f = np.fft.fftshift(np.fft.fftfreq(256, 1 / fs)); f = f[np.abs(f) < HALF[iw]]; nb = len(f)
        ln, a, q = tr[key + "_ln"], tr[key + "_f"].astype(int), tr[key + "_q"]
        assert a.max() < nb, (iw, a.max(), nb)
        L, F = a.shape[:2]
        w = np.zeros((L, nb)); np.add.at(w, (np.repeat(np.arange(L), F * 3), a.ravel()), 10 ** (q.ravel() / 40.) - 1)
        w = w / F + 1; w *= (10 ** (np.maximum(lev[iw][ln], 0) / 10) / w.mean(1))[:, None]
        rows = np.clip(((z[f"{iw}_t"][ln].astype(float) - t0) / WDT).astype(int), 0, nt - 1)
        cols = ((F0 + f - WF0) / WDF).astype(int)
        R_, C_ = np.repeat(rows, nb), np.tile(cols, L)
        np.add.at(S, (R_, C_), w.ravel()); np.add.at(N, (R_, C_), 1)
    with np.errstate(all="ignore"):
        db = 10 * np.log10(S / N)
    v = np.where(N > 0, np.clip(np.nan_to_num(db) * 5, 0, 250), 255).astype(np.uint8)
    return dict(nt=nt, nf=nf, dt=WDT, f0=WF0, df=WDF, b=base64.b64encode(v.tobytes()).decode())
r2 = lambda v, n=2: None if v is None or not np.isfinite(v) else round(float(v), n)
for d, m in sorted(meta.items()):
    ef, sf = ECHO / f"{d}.npz", SIG / f"{d}.json"
    if not ef.exists() or not sf.exists():
        continue
    z, s = np.load(ef), json.loads(sf.read_text(encoding="utf-8"))
    t0 = min(float(z[f"{iw}_t"][0]) for iw in FS if f"{iw}_t" in z.files)
    base = ground.baseline(d, profiles); b0 = profiles[d]["t0"]
    if base is None: no_ref.append(d)
    ground.clean_noise(s["rows"], base, b0)
    prof, lev = {}, {}
    for iw in FS:
        if f"{iw}_t" not in z.files: continue
        t = z[f"{iw}_t"].astype(float); E = lev[iw] = np.nan_to_num(z[f"{iw}_E"].astype(float)) - ground.at(base, b0, t, int(iw[2]) - 1); t = t - t0
        b = (t / BIN).astype(int); u = np.unique(b)
        prof[iw] = [[round(float(k * BIN), 1), r2(max(np.median(E[b == k]), 0), 1)] for k in u]
    R = s["rows"]; n = len(R)
    share = {k: round(sum(k in x["kinds"] for x in R) / n, 4) for k in KINDS}
    # уривки слабкої розгортки інколи схожі на окремі імпульси: відкидаємо все, що має нахил розгортки цієї ж сцени
    sl = [float(np.median(a)) for a in ([x["sweep"][k] for x in R if x["sweep"] and x["sweep"][k]] for k in ("up", "down")) if a]
    for x in R:
        x["pulse"] = [p for p in x["pulse"] if not any(abs(p["k"] - a) < .25 * abs(a) for a in sl)]
        if not x["pulse"] and "pulse" in x["kinds"]: x["kinds"].remove("pulse")
    share["pulse"] = round(sum("pulse" in x["kinds"] for x in R) / n, 4)
    clean = round(sum(not x["kinds"] for x in R) / n, 4)
    nt_ = np.array([x["t"] for x in R if "noise" in x["kinds"]])
    s["examples"] = [e for e in s["examples"] if e["kind"] != "noise" or (len(nt_) and np.abs(nt_ - e["t"]).min() < .02)]
    if not share["pulse"]: s["examples"] = [e for e in s["examples"] if e["kind"] != "pulse"]
    kb = {}
    for x in R:
        b = int((x["t"] - t0) / BIN); c = kb.setdefault(b, collections.Counter()); c["n"] += 1
        for k in x["kinds"]: c[k] += 1
    strip = [[round(b * BIN, 1)] + [round(c[k] / c["n"], 2) for k in KINDS] for b, c in sorted(kb.items())]
    cw, share["cw"] = line_events(z, t0); share["cw"] = round(share["cw"], 4)
    sw = [(x["t"] - t0, x["sweep"]) for x in R if x["sweep"]]
    pu = [(x["t"] - t0, F0 + p["f"], p["dur"], p["k"], p["snr"]) for x in R for p in x["pulse"]]
    # канали: події з близькою частотою (±0,15 МГц)
    ch, rest = [], sorted(cw, key=lambda c: -c[1])
    while rest:
        g = [c for c in rest if abs(c[2] - rest[0][2]) < .15]; rest = [c for c in rest if abs(c[2] - g[0][2]) >= .15]
        ch.append(dict(f=r2(np.median([c[2] for c in g]), 2), n=len(g), sec=r2(sum(c[1] for c in g)), snr=r2(np.median([c[3] for c in g]), 0), iw=sorted({c[4] for c in g})))
    for c in cw: allcw.append((d, m["sat"], c[2], 1))
    per = [x["period"] for _, x in sw if x["period"]]; ups = [x["up"] for _, x in sw if x["up"]]; dn = [x["down"] for _, x in sw if x["down"]]
    q = lambda a, p: r2(np.percentile(a, p), 2) if len(a) else None
    sweep = None if not sw else dict(n=len(sw), many=round(sum(bool(x.get("many")) for _, x in sw) / len(sw), 2), lo=r2(F0 + np.percentile([x["lo"] for _, x in sw], 5), 0), hi=r2(F0 + np.percentile([x["hi"] for _, x in sw], 95), 0),
        period=[q(per, 25), q(per, 50), q(per, 75)] if len(per) >= 5 else None, n_period=len(per), up=q(ups, 50), down=q(dn, 50))
    # лінія стоїть на краю розгортки (той самий передавач?)
    both = [(x["cw"][0][0], x["sweep"]) for x in R if x["cw"] and x["sweep"]]
    edge = sum(min(abs(c - v["lo"]), abs(c - v["hi"])) < 1.5 for c, v in both)
    wf = 1 - clean; emax = max(p[1] for v in prof.values() for p in v)
    th = lambda a, k: a[:: max(1, len(a) // k)]
    head = dict(d=f"{d[:4]}-{d[4:6]}-{d[6:]}", id=m["id"], sat=m["sat"], pass_=m["pass"], wide=round(wf, 4), emax=r2(emax, 1), clean=clean, share=share,
                channels=[c["f"] for c in sorted(ch, key=lambda c: -c["sec"])[:4]], sweep_period=sweep["period"][1] if sweep and sweep["period"] else None, n_pulse=len(pu))
    summary.append(head)
    for e in s["examples"]:
        e["info"] = {k: v for k, v in e["info"].items() if v}
        e["t"] = r2(e["t"] - t0, 1)
        for k in ("E", "f0", "f1", "us"): e[k] = r2(e[k], 1)
    dur = r2(max(p[-1][0] for p in prof.values()), 1); tf = SIG / f"{d}_tracks.npz"
    json.dump(dict(**head, wf=waterfall(z, np.load(tf), t0, dur, lev) if tf.exists() else None, dur=dur, lines=n, prof=prof, strip=strip, ch=ch, sweep=sweep, both=[len(both), edge],
                   cw=[[r2(c[0]), r2(c[1], 3), r2(c[2]), c[4]] for c in cw], sw=[[r2(a), r2(F0 + v["lo"], 1), r2(F0 + v["hi"], 1)] for a, v in th(sw, 250)],
                   pulse=[[r2(a), r2(b), r2(c, 1), r2(k, 3), r2(e, 0)] for a, b, c, k, e in th(pu, 200)], examples=s["examples"]),
              open(out / f"{d}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("сцен із сигналами:", len(summary), "без еталона суші:", len(no_ref))
if not BR:   # приклади спектрограм: лише ті, на які посилаються дані
    (D / "signals" / loc).mkdir(parents=True, exist_ok=True)
    for x in summary:
        for e in json.loads((out / f"{x['d'].replace('-', '')}.json").read_text(encoding="utf-8"))["examples"]: shutil.copy2(SIG / "img" / e["img"], D / "signals" / loc)

# 3. Ночі ударів
tg = {x["night"]: x for x in csv.DictReader(open(ROOT / "data/telegram/events.csv", encoding="utf-8-sig"))}
strikes = []
if BR:   # перевірені ночі ударів є лише для моста
    for x in csv.DictReader(open(ROOT / "analysis/events_checked.csv", encoding="utf-8-sig")):
        if x["manual_ok"] != "1": continue
        t = tg.get(x["night"], {}); src = x["source"] if re.match(r"^https://", x["source"]) else None
        link = t.get("first_link", ""); link = link if re.match(r"^https://t\.me/[\w/]+$", link) else None
        strikes.append(dict(night=x["night"], hit=x["kind"].startswith("міст"), kind=x["kind"], source=src, tg_channels=int(t.get("channels_area") or 0),
                            tg_posts=int(t.get("n_posts") or 0), closed=int(t.get("bridge_closed") or 0), tg_link=link))
    (D / "strikes").mkdir(exist_ok=True)
    json.dump(dict(location=loc, note="Ніч 17.11 означає вечір 16.11 і ранок 17.11 за місцевим часом.", items=strikes), open(D / "strikes" / f"{loc}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 4. Удар проти звичайного дня: знімок від -12 до +36 год від півночі UTC ночі удару. Перестановки всередині кожного супутника.
rng = np.random.default_rng(1)
def near(start, only_hit):
    t = dt.datetime.fromisoformat(start.replace("Z", "+00:00")).replace(tzinfo=None)
    return any(-12 <= (t - dt.datetime.fromisoformat(s["night"])).total_seconds() / 3600 <= 36 for s in strikes if s["hit"] or not only_hit)
def test(vals, flag, sat):
    v, f, s = np.array(vals, float), np.array(flag), np.array(sat)
    if f.sum() < 3: return None
    obs = v[f].mean() - v[~f].mean(); k = 0; N = 10000
    groups = [np.flatnonzero(s == a) for a in set(sat)]
    for _ in range(N):
        g = f.copy()
        for ix in groups: g[ix] = rng.permutation(f[ix])
        k += abs(v[g].mean() - v[~g].mean()) >= abs(obs) - 1e-12
    return dict(n=int(f.sum()), n_other=int((~f).sum()), mean=r2(v[f].mean(), 4), other=r2(v[~f].mean(), 4), p=r2((k + 1) / (N + 1), 3))
def trend(days, vals):
    """Рангова кореляція з датою та її випадковість (перестановки)."""
    def k(v):   # однаковим значенням середній ранг, інакше нулі самі дають тренд
        _, i, n = np.unique(np.asarray(v), return_inverse=True, return_counts=True); e = np.cumsum(n)
        return ((2 * e - n - 1) / 2)[i]
    a, b = k([dt.date.fromisoformat(x).toordinal() for x in days]), k(vals); r = np.corrcoef(a, b)[0, 1]
    return dict(rho=r2(r), p=r2((1 + sum(abs(np.corrcoef(a, rng.permutation(b))[0, 1]) >= abs(r) for _ in range(5000))) / 5001, 3))
cmp_ = {}
S = summary; st = [meta[x["d"].replace("-", "")]["start"] for x in S]
for name, hit in (("all", False), ("hit", True)) if BR else ():
    fl = [near(a, hit) for a in st]
    if S:
        cmp_[name] = dict(wide=test([x["wide"] for x in S], fl, [x["sat"] for x in S]), sweep=test([x["share"]["sweep"] for x in S], fl, [x["sat"] for x in S]),
                          days=[x["d"] for x, a in zip(S, fl) if a])
    its = [i for i in idx["items"] if i["window"]["mean_excess"] is not None]
    cmp_.setdefault(name, {})["grd"] = test([i["window"]["mean_excess"] for i in its], [near(i["start"], hit) for i in its], [i["sat"] for i in its])
for k, v in cmp_.items(): print(k, v)

# 5. Зведення: канали, цілі мегагерци, розгортка, квартали
by = collections.defaultdict(lambda: [0, set()])
for d, sat, f, n in allcw: by[round(f)][0] += n; by[round(f)][1].add(d)
fr = np.array([c[2] for c in allcw]); near_int = float((np.abs(fr - np.round(fr)) < .05).mean()) if len(fr) else None
chan = [dict(f=k, n=v[0], days=len(v[1]), first=min(v[1]), last=max(v[1])) for k, v in sorted(by.items(), key=lambda q: -len(q[1][1]))]
pers = [x["sweep_period"] for x in S if x["sweep_period"]]
full = [json.loads((out / f"{x['d'].replace('-', '')}.json").read_text(encoding="utf-8")) for x in S]
puls = [p for x in full for p in x["pulse"]]
qq = collections.defaultdict(list)
for x in S: qq[f"{x['d'][:4]} {'I II III IV'.split()[(int(x['d'][5:7]) - 1) // 3]}"].append(x)
glob = dict(generated=dt.date.today().isoformat(), n=len(S), days_with={k: int(sum(x["share"][k] >= .005 for x in S)) for k in KINDS},
            mean_share={k: r2(np.mean([x["share"][k] for x in S]), 4) for k in KINDS} if S else {}, mean_wide=r2(np.mean([x["wide"] for x in S]), 4) if S else None,
            channels=chan[:14], channels_total=len(allcw), near_integer=r2(near_int, 3) if near_int is not None else None,
            sweep_period=[r2(np.percentile(pers, p), 0) for p in (10, 50, 90)] if pers else None, both=[sum(x["both"][0] for x in full), sum(x["both"][1] for x in full)],
            pulse=dict(n=len(puls), dur=[r2(np.percentile([p[2] for p in puls], q), 0) for q in (10, 50, 90)], days=sum(x["n_pulse"] > 0 for x in S)) if puls else None,
            quarters=[dict(q=k, n=len(v), wide=r2(np.mean([x["wide"] for x in v]), 4), **{a: r2(np.mean([x["share"][a] for x in v]), 4) for a in KINDS}) for k, v in sorted(qq.items(), key=lambda a: a[1][0]["d"])],
            compare=cmp_, trend=trend([x["d"] for x in S], [x["wide"] for x in S]), no_ref=len(no_ref))
json.dump(dict(scenes=S, all=glob), open(out / "summary.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(json.dumps(glob, ensure_ascii=False)[:2500])
