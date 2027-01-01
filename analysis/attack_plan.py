"""План записів за датами з Telegram: ночі, коли атаку на саме це місце підтвердили 6+ каналів з обох сторін, і тихі проходи тієї ж траси для пари.

Беремо лише проліт у ту саму добу (18:00-18:00 за Києвом). Для найгучніших подій (20+ каналів) без прольоту в цю добу беремо наступну, з позначкою offset=1.
Тихий проліт: та сама траса, 6-24 дні від події, жодного каналу про влучання в цьому місці. Якщо такий уже пораховано, нічого не качаємо.
    .venv\\Scripts\\python.exe -X utf8 analysis\\attack_plan.py
    .venv\\Scripts\\python.exe -X utf8 analysis\\signals_collect.py attack_novorossiysk ... --net 4 --procs 3
Вихід: data/analysis/raw/signals/attack_<місце>/plan.json (role: attack / quiet) і data/analysis/attack_pairs.json
"""
from __future__ import annotations
import csv, datetime as dt, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "analysis")]
import collect_all as C  # noqa: E402
import signals_collect as S  # noqa: E402
from rfi_probe.catalogue import search  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402
FRONT = {"belgorod", "kursk", "donetsk", "luhansk"}   # там удари майже щодня, «тихих» діб немає
MIN, BIG = 6, 20


def passes(loc) -> dict[tuple[str, int], dt.datetime]:
    """{(дата, траса): початок}; траса = хвилина прольоту, з двох сусідніх записів той, де місце ближче до середини."""
    s, _ = C.sess(); m = .03; prods = []
    for a, b in ((dt.date(2025, 1, 1), dt.date(2025, 9, 1)), (dt.date(2025, 9, 1), dt.date(2026, 5, 1)), (dt.date(2026, 5, 1), dt.date(2027, 1, 1))):
        prods += search(s, (loc.lon - m, loc.lat - m, loc.lon + m, loc.lat + m), a, b, 1000, "IW_RAW_")
    out: dict[tuple, tuple] = {}
    for p in prods:
        if "_0SDV_" not in p.name: continue
        t, _ = C._parse_name_times(p.name); lat = [float(y) for y in re.findall(r"-?\d+\.?\d* (-?\d+\.?\d*)", p.footprint)]
        d = abs((min(lat) + max(lat)) / 2 - loc.lat) if lat else 9.0; k = (f"{t:%Y-%m-%d}", round((t.hour * 60 + t.minute) / 4))
        if k not in out or d < out[k][0]: out[k] = (d, t)
    return {k: v[1] for k, v in out.items()}


def have(place: str) -> dict[tuple[str, int], str]:
    """Уже пораховані записи: {(дата, траса): папка}."""
    out = {}
    for name in (place, f"evening_{place}", f"attack_{place}"):
        if name != place and not (S.OUT / name / "plan.json").exists(): continue
        for i in S.index_items(name):
            t = dt.datetime.fromisoformat(i["start"][:19])
            if S.ready(name, f"{t:%Y%m%d}"): out[f"{t:%Y-%m-%d}", round((t.hour * 60 + t.minute) / 4)] = name
    return out


def near(d: dict, day: str, tr: int):
    """Траса може потрапити в сусідню чотирихвилинку."""
    return next(((day, tr + o) for o in (0, 1, -1) if (day, tr + o) in d), None)


def main() -> None:
    A = {(r["date"], r["place"]): r for r in csv.DictReader(open(ROOT / "data/telegram/attacks.csv", encoding="utf-8-sig"))}
    locs = [l for l in load_locations() if l.id not in FRONT and l.id != "control"]
    with ThreadPoolExecutor(4) as ex: found = dict(zip((l.id for l in locs), ex.map(passes, locs)))
    pairs, total = [], 0
    for l in locs:
        P, H, plan, stat = found[l.id], have(l.id), {}, [0, 0, 0, 0]
        hits = lambda d: int(A[d, l.id]["hit_channels"]) if (d, l.id) in A else 0
        for (d, p), r in sorted(A.items()):
            if p != l.id or r["level"] != "both" or hits(d) < MIN or not "2025-01-01" <= d < "2027": continue
            stat[0] += 1; nx = str(dt.date.fromisoformat(d) + dt.timedelta(1))
            same = [k for k in P if k[0] == d]; off = 0
            if not same and hits(d) >= BIG: same, off = [k for k in P if k[0] == nx], 1
            if not same: continue
            stat[1] += 1
            k = min(same, key=lambda k: (near(H, *k) is None, k[1]))   # спершу вже готовий, потім ранковий
            q = [(near(H, *(c := (str(dt.date.fromisoformat(k[0]) + dt.timedelta(o)), k[1]))) is None, abs(o), near(P, *c)) for o in range(-24, 25) if abs(o) >= 6]
            q = [x for x in q if x[2] and hits(x[2][0]) == 0]
            if not q: continue
            q = min(q)[2]; pairs.append({"place": l.id, "event": d, "channels": hits(d), "offset": off, "attack": list(k), "quiet": list(q)})
            for role, x in (("attack", k), ("quiet", q)):
                if near(H, *x) is None and x[0] not in {i["start"][:10] for i in plan.values()}:
                    plan[x] = {"id": f"raw_{P[x]:%Y%m%dT%H%M%S}", "start": (P[x] + dt.timedelta(seconds=2)).isoformat(), "role": role, "event": d}; stat[2 + (role == "quiet")] += 1
        f = S.OUT / f"attack_{l.id}" / "plan.json"; f.parent.mkdir(parents=True, exist_ok=True)
        old = {i["id"]: i for i in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
        f.write_text(json.dumps(sorted((old | {i["id"]: i for i in plan.values()}).values(), key=lambda i: i["start"]), indent=0), encoding="utf-8")
        total += len(plan); print(f"{l.id:20} подій {stat[0]:3}, з прольотом {stat[1]:3}, качати: атак {stat[2]:3}, тихих {stat[3]:3}")
    (ROOT / "data/analysis/attack_pairs.json").write_text(json.dumps(pairs, indent=0), encoding="utf-8")
    print(f"пар {len(pairs)}, записів качати до {total} (сусідні місця часто на одному записі)")


if __name__ == "__main__":
    main()
