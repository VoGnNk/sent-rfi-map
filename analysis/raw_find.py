"""Шукає RAW (Level-0) над точкою у вказані дні, друкує вузли продукту й розміри (нічого не качає)."""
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
s = new_session(); user, pwd = credentials(); tok = TokenProvider(user, pwd, s)
for d in sys.argv[2:]:
    d0 = date.fromisoformat(d)
    for pr in search(s, (p["lon"] - .03, p["lat"] - .03, p["lon"] + .03, p["lat"] + .03), d0, d0 + timedelta(days=1), 10, "IW_RAW_"):
        root = _nodes_url(pr, [_root_node(pr)]) + "/Nodes"
        nodes = safe_get(s, root, token=tok.token()).json().get("result", [])
        print(d, pr.name, pr.id)
        for n in nodes:
            print("   ", n["Name"], int(n.get("ContentLength", 0)), "ГБ" if False else "")
