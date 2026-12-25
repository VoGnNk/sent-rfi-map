"""Дотягує свіжі дні FIRMS для всіх точок і зливає з наявними (не перекачує весь період).   python analysis\\firms_append.py 2026-12-14 2026-12-25"""
import datetime as dt, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import events  # noqa: E402
from rfi_probe.http import new_session  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402
a, b = (dt.date.fromisoformat(x) for x in sys.argv[1:3])
locs = load_locations(); km = 25.0; pad = km / 111 + .1
area = (min(l.lon for l in locs) - pad, min(l.lat for l in locs) - pad, max(l.lon for l in locs) + pad, max(l.lat for l in locs) + pad)
try:
    rows = events.fetch_firms_area(new_session(), area, a, b)
except Exception as e:  # noqa: BLE001
    sys.exit(f"FIRMS: {type(e).__name__} (подробиці сховано, у них є ключ)")
print("детекцій", len(rows))
for l in locs:
    p = ROOT / "web/public/data/events" / f"{l.id}.json"; d = json.loads(p.read_text(encoding="utf-8"))
    new = events.firms_daily([r for r in rows if events.haversine_km(l.lat, l.lon, r["lat"], r["lon"]) <= km])
    d["firms_daily"] = sorted([x for x in d["firms_daily"] if not a.isoformat() <= x["date"] < b.isoformat()] + new, key=lambda x: x["date"])
    d["end"] = max(d["end"], b.isoformat()); p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if new: print(l.id, [(x["date"], x["n"], x["frp_max"]) for x in new][:6])
