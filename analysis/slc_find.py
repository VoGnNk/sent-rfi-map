"""Шукає SLC-продукти над точкою у вказані дні й друкує розміри VV-tiff по підсмугах (нічого не качає).
Запуск: .venv\\Scripts\\python.exe analysis\\slc_find.py kerch_bridge 2025-11-08 2026-11-08 ..."""
from __future__ import annotations
import json, sys
from datetime import date, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider
from rfi_probe.catalogue import search
from rfi_probe.config import credentials
from rfi_probe.download import _nodes_url, _root_node
from rfi_probe.http import new_session, safe_get

loc = sys.argv[1]
cfg = json.loads((ROOT / "config" / "locations.json").read_text(encoding="utf-8"))
items = cfg if isinstance(cfg, list) else cfg.get("locations", cfg)
p = next(x for x in items if x["id"] == loc)
lat, lon = p["lat"], p["lon"]
s = new_session(); user, pwd = credentials(); tok = TokenProvider(user, pwd, s)
for d in sys.argv[2:]:
    d0 = date.fromisoformat(d)
    prods = search(s, (lon - .03, lat - .03, lon + .03, lat + .03), d0, d0 + timedelta(days=1), 10, "IW_SLC_")
    for pr in prods:
        url = _nodes_url(pr, [_root_node(pr), "measurement"]) + "/Nodes"
        nodes = safe_get(s, url, token=tok.token()).json().get("result", [])
        vv = [(n["Name"], int(n.get("ContentLength", 0))) for n in nodes if "-vv-" in n["Name"].lower()]
        print(d, pr.name, pr.id, "VV: %.2f ГБ" % (sum(v[1] for v in vv) / 1e9), [v[0][:14] for v in vv])
