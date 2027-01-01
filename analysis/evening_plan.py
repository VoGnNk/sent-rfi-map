"""План вечірніх записів RAW (близько 15:20-15:35 UTC, 17-18 год за Києвом) для трьох трас: міст, Севастополь, Новоросійськ із Туапсе.

Після 1 листопада 2026 беремо кожен проліт, раніше рідше, а ті самі місяці 2025 року потрібні для порівняння за сезоном.
    .venv\\Scripts\\python.exe -X utf8 analysis\\evening_plan.py
    .venv\\Scripts\\python.exe -X utf8 analysis\\signals_collect.py evening_kerch_bridge evening_sevastopol evening_novorossiysk --net 4 --procs 3
Повторний запуск плану лише додає нові дати.
"""
from __future__ import annotations
import datetime as dt, json, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "analysis")]
import collect_all as C  # noqa: E402
import signals_collect as S  # noqa: E402
from rfi_probe.catalogue import search  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402

TRACK = {"kerch_bridge": 15 * 60 + 27, "sevastopol": 15 * 60 + 35.5, "novorossiysk": 15 * 60 + 19}   # хвилина прольоту потрібної траси
# (від, до, скільки прольотів узяти рівномірно; None = усі)
WINDOWS = [("2025-01-01", "2025-08-01", 5), ("2025-08-01", "2025-11-01", 5), ("2025-11-01", "2026-01-01", 5), ("2026-01-01", "2026-04-01", 3),
           ("2026-04-01", "2026-08-01", 6), ("2026-08-01", "2026-11-01", 7), ("2026-11-01", "2027-01-01", None)]


def pick(days: list[str], n: int | None) -> list[str]:
    """n днів, рівномірно розкиданих по списку."""
    if n is None or len(days) <= n:
        return days
    return [days[i] for i in np.unique(np.linspace(0, len(days) - 1, n).round().astype(int))]


def passes(loc) -> dict[str, dt.datetime]:
    """{дата: початок запису} на потрібній трасі; з двох сусідніх записів беремо той, де місце ближче до середини."""
    s, _ = C.sess(); m = .03; prods = []
    for a, b in ((dt.date(2025, 1, 1), dt.date(2025, 9, 1)), (dt.date(2025, 9, 1), dt.date(2026, 5, 1)), (dt.date(2026, 5, 1), dt.date(2027, 1, 1))):
        prods += search(s, (loc.lon - m, loc.lat - m, loc.lon + m, loc.lat + m), a, b, 1000, "IW_RAW_")
    out: dict[str, tuple] = {}
    for p in prods:
        t, _ = C._parse_name_times(p.name)
        if "_0SDV_" not in p.name or abs(t.hour * 60 + t.minute + t.second / 60 - TRACK[loc.id]) > 2:
            continue
        lat = [float(y) for y in re.findall(r"-?\d+\.?\d* (-?\d+\.?\d*)", p.footprint)]
        d = abs((min(lat) + max(lat)) / 2 - loc.lat) if lat else 9.0
        k = f"{t:%Y%m%d}"
        if k not in out or d < out[k][0]:
            out[k] = (d, t)
    return {k: v[1] for k, v in sorted(out.items())}


def main() -> None:
    locs = {l.id: l for l in load_locations()}
    with ThreadPoolExecutor(3) as ex:
        found = dict(zip(TRACK, ex.map(lambda k: passes(locs[k]), TRACK)))
    for k, P in found.items():
        name, days = f"evening_{k}", set()
        for a, b, n in WINDOWS:
            days |= set(pick([d for d in P if a.replace("-", "") <= d < b.replace("-", "")], n))
        f = S.OUT / name / "plan.json"; f.parent.mkdir(parents=True, exist_ok=True)
        old = {i["start"][:10].replace("-", ""): i for i in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
        new = {d: {"id": f"{name}_{d}", "start": (P[d] + dt.timedelta(seconds=2)).isoformat()} for d in days}
        items = dict(sorted((new | old).items()))
        f.write_text(json.dumps(list(items.values()), indent=0), encoding="utf-8")
        have = {i["start"][:10].replace("-", ""): dt.datetime.fromisoformat(i["start"][:19]) for i in S.index_items(S.BRIDGE)}
        src, dst, copied = S.dirs(S.BRIDGE), S.dirs(name), 0
        for d in items:   # вечірні записи моста вже пораховано раніше
            if d in have and abs(have[d] - P.get(d, have[d] + dt.timedelta(1))) < dt.timedelta(seconds=30) and S.ready(S.BRIDGE, d) and not S.ready(name, d):
                for x in dst: x.mkdir(parents=True, exist_ok=True)
                for p in src[2].glob(f"{d}_*.jpg"): shutil.copy2(p, dst[2])
                shutil.copy2(src[1] / f"{d}.npz", dst[1]); shutil.copy2(src[0] / f"{d}_tracks.npz", dst[0]); shutil.copy2(src[0] / f"{d}.json", dst[0]); copied += 1
        print(f"{name}: прольотів у каталозі {len(P)}, у плані {len(items)}, уже готових {copied}; " + ", ".join(f"{a[:7]}: {sum(a.replace('-', '') <= d < b.replace('-', '') for d in items)}" for a, b, _ in WINDOWS) + f"; останній {max(items)}")


if __name__ == "__main__":
    main()
