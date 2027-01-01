"""Дані й картинки сторінки «Історія»: web/src/story.json і web/public/story/*.webp (лежать поруч із сайтом, тому відкриваються одразу).

    .venv\\Scripts\\python.exe -X utf8 analysis\\export_story.py      (після web_images.py, export_regions.py, telegram_attacks.py і порівняння пар)
"""
from __future__ import annotations

import collections
import csv
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from readme_figures import example

ROOT = Path(__file__).resolve().parent.parent
D, OUT, TG = ROOT / "web/public/data", ROOT / "web/public/story", ROOT / "data/telegram"
CRIMEA = {"kerch_bridge", "sevastopol", "belbek", "saky", "dzhankoi", "feodosia", "crimea"}
CALM, LOUD, MIN_CH = "2025-09-26", "2026-12-21", 6
J = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))


def attacks() -> tuple[list, int]:
    """Доби з влучаннями в Криму по місяцях. Рахуємо лише канали, що писали весь час, інакше приріст дали б нові канали."""
    steady = set(J(TG / "monthly.json")["steady_channels"]); hit = collections.defaultdict(lambda: collections.defaultdict(set))
    for r in csv.DictReader(open(TG / "attack_posts.csv", encoding="utf-8-sig")):
        if r["channel"] in steady and r["place"] in CRIMEA and "2025" <= r["date"] < "2027":
            x = hit[r["date"], r["place"]]; x["ua" if r["side"] in ("ua", "ind") else "ru"].add(r["channel"])
            if r["hit"] == "1": x["hit"].add(r["channel"])
    for n in (4, 5, 6, 8):   # чи не залежить висновок від порога
        c = collections.Counter(d[:7] for d in {d for (d, _), x in hit.items() if x["ua"] and x["ru"] and len(x["hit"]) >= n}); print("каналів від", n, [c[f"{y}-{m:02}"] for y in (2025, 2026) for m in range(1, 13)])
    c = collections.Counter(d[:7] for d in {d for (d, _), x in hit.items() if x["ua"] and x["ru"] and len(x["hit"]) >= MIN_CH})
    return [[c[f"{y}-{m:02}"] for m in range(1, 13)] for y in (2025, 2026)], len(steady)


def pairs() -> dict:
    """Ранкові пари «ніч атаки / тиха ніч» (перевірка визначена до збору даних)."""
    R = [r for r in J(ROOT / "data/analysis/pairs_result.json") if r["attack"][1] < 180]; a, q = (np.array([r[k][0] for r in R]) for k in "aq")
    g = collections.defaultdict(list)
    for r, x in zip(R, a - q): g[r["event"]].append(x)
    d = np.array([sum(v) for v in g.values()]); z = (np.random.default_rng(5).choice([-1, 1], (20000, len(d))) * d).sum(1)
    return dict(n=len(R), nights=len(g), attack=round(a.mean(), 1), quiet=round(q.mean(), 1), diff=round((a - q).mean(), 2), lim=round(float(np.quantile(abs(z), .95)) / len(R), 2), p=round(float((1 + (abs(z) >= abs(d.sum())).sum()) / 20001), 2),
                more=int((a > q).sum()), dots=sorted(round(float(x), 1) for x in a - q))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True); scenes = J(D / "scenes.json"); reg = J(D / "regions.json"); types = J(D / "types.json")
    idx = {p["id"]: J(D / "images" / p["id"] / "index.json")["items"] for p in scenes["points"]}; K = idx["kerch_bridge"]
    for n, day in (("calm", CALM), ("loud", LOUD)): shutil.copy(D / "images/kerch_bridge" / next(i for i in K if i["start"][:10] == day)["image"], OUT / f"{n}.webp")
    T, cols = 200, 7; sheet, places = Image.new("RGB", (T * cols, T * 3)), []
    for k, p in enumerate(scenes["points"]):   # найсильніший повний знімок кожного місця
        ok = [i for i in idx[p["id"]] if i["window"]["mean_excess"] is not None and (i.get("coverage") or 1) > .9]; i = max(ok, key=lambda i: i["window"]["mean_excess"])
        sheet.paste(Image.open(D / "images" / p["id"] / i["image"]).convert("RGB").resize((T, T), Image.LANCZOS), (k % cols * T, k // cols * T))
        places.append(dict(id=p["id"], name=p["name"], n=len(idx[p["id"]]), v=round(i["window"]["mean_excess"], 1), d=i["start"][:10]))
    sheet.save(OUT / "places.webp", "WEBP", quality=68, method=6)
    two = lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and s["period"] and s["hi"] - s["lo"] > 25
    sig = []
    for kind, loc, ok in (("saw", "kerch_bridge", lambda e: two(e) and abs(e["info"]["sweep"]["down"]) > 2.5 * e["info"]["sweep"]["up"]), ("tri", "morozovsk", lambda e: (s := e["info"]["sweep"])["up"] and s["down"] and .7 < -s["down"] / s["up"] < 1.4),
                          ("cw", "kerch_bridge", lambda e: not e["info"].get("sweep")), ("pulse", "kerch_bridge", lambda e: True)):
        day, e = example(loc, {"saw": "sweep", "tri": "sweep"}.get(kind, kind), ok); f = next(p for p in (D / "signals" / loc / e["img"], D / "signals" / e["img"]) if p.exists())
        Image.open(f).convert("RGB").resize((720, 374), Image.LANCZOS).save(OUT / f"{kind}.webp", "WEBP", quality=70, method=6); sig.append(dict(k=kind, loc=loc, d=day, f0=round(e["f0"]), f1=round(e["f1"]), us=round(e["us"])))
    att, steady = attacks()
    out = dict(images=sum(map(len, idx.values())), bridge=[[i["start"][:10], i["sat"], None if i["window"]["mean_excess"] is None else round(i["window"]["mean_excess"], 2)] for i in K],
               strikes=[dict(n=s["night"], hit=s["hit"]) for s in J(D / "strikes/kerch_bridge.json")["items"]], attacks=att, channels=steady, posts=sum(1 for _ in csv.DictReader(open(TG / "activity.csv", encoding="utf-8-sig"))), pairs=pairs(), signals=sig, places=places,
               share={p["id"]: p["sweep"] for p in reg["places"]}, passes={p["id"]: p["n"] for p in reg["places"]}, azov=reg["azov"], far=reg["far"], raw=reg["n"], rpass=reg["passes"], last=reg["last"],
               types=dict(n=types["n"], other=types["other"], lo=types["lo"], step=types["step"], hist=types["hist"], rates=[t["rate"] for t in types["types"]]))
    (ROOT / "web/src/story.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print({k: out[k] for k in ("images", "attacks", "channels", "posts", "signals")}, {k: v for k, v in out["pairs"].items() if k != "dots"}); print({p.name: p.stat().st_size // 1024 for p in OUT.iterdir()}, (ROOT / "web/src/story.json").stat().st_size)


if __name__ == "__main__":
    main()
