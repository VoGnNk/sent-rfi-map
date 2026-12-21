"""Застосовує шар «RAW + знімок» до сцен моста, де вікно лежить у підсмугах IW1/IW2 (для IW3 зсув часу не відкалібровано).

Піксель вікна червоний, якщо (а) GRD-кандидат по стеку знімків піднятий (stack.compute_excess), І (б) ехо-пакети RAW у той момент часу й у цій
підсмузі показують підйом завади >= GATE дБ. Час рядка й межі підсмуг беруться з анотації GRD, зсув RAW->рядок: IW1 0 с, IW2 +1,25 с.
Сцени без RAW, без анотації, з IW3 у вікні або з малим стеком лишаються зі старим шаром по блоках.
    .venv\\Scripts\\python.exe -I analysis\\raw_apply.py kerch_bridge
"""
from __future__ import annotations
import collections, glob, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import raw_layer as R  # noqa: E402
from rfi_probe import stack  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402
from rfi_probe.pipeline import write_index  # noqa: E402

GATE = 3.0
LAGS = (0.0, 1.25, None)       # IW1, IW2, IW3 (не відкалібровано)
MAX_IW3 = 0.15                 # допустима частка пікселів вікна в IW3

loc_id = sys.argv[1] if len(sys.argv) > 1 else "kerch_bridge"
loc = next(l for l in load_locations() if l.id == loc_id)
root = ROOT / "web/public/data/images" / loc_id
wins = {}
for f in sorted(glob.glob(str(stack.windows_dir(loc) / "*.npz"))):
    z = np.load(f); n = Path(f).stem; wins[n] = (z, stack._signature(n, z))
groups = collections.defaultdict(list)
for n, (_, sig) in wins.items():
    if sig: groups[sig].append(n)
caches = {}
for p in root.glob("*.json"):
    if p.name != "index.json":
        it = json.loads(p.read_text(encoding="utf-8")).get("item")
        if it: caches[it["id"]] = p
done = skipped = 0
reasons = collections.Counter()
for sig, names in groups.items():
    if len(names) < stack.MIN_GROUP:
        reasons["малий стек"] += len(names); continue
    cands = stack.compute_excess([wins[n][0]["db"].astype(np.float32) for n in names])
    for n, cand in zip(names, cands):
        z = wins[n][0]; date = n.split("_")[4][:8]
        ef = ROOT / "data/analysis/raw/echo" / f"{date}.npz"; ga = R.grd_annot(n)
        if not ef.exists() or ga is None or n not in caches:
            reasons["нема RAW/анотації"] += 1; continue
        shape = tuple(int(v) for v in z["shape"]); col, row = z["col"], z["row"]
        valid = col > 0
        f3 = float((col[valid] > ga[1][1]).mean())
        if f3 > MAX_IW3:
            reasons["вікно в IW3"] += 1; continue
        # зсув часу для підсмуг IW1/IW2 (піксель у IW3, якщо таких мало, дістає зсув IW2: їх мало)
        raw = R.raw_pixel_map(row, col, shape, ga[0], np.load(ef), (LAGS[0], LAGS[1], LAGS[1]), ga[1])
        e = np.where(np.nan_to_num(raw, nan=-9) >= GATE, cand, 0.0).astype(np.float32)
        e[~np.isfinite(cand)] = np.nan
        c = json.loads(caches[n].read_text(encoding="utf-8")); item = c["item"]
        stack._overlay_png(e, z["db"].astype(np.float32), root / item["overlay"], lo=3.0, hi=11.0)
        item.setdefault("window_old", item["window"])
        item["window"] = stack._metrics(e, z["db"].astype(np.float32))
        item["detector"] = "raw"
        item["raw_gate"] = {"gate_db": GATE, "share_raw": round(float((np.nan_to_num(raw, nan=-9) >= GATE)[valid].mean()), 3)}
        stack._write_retry(caches[n], json.dumps(c, ensure_ascii=False)); done += 1
write_index(loc, stack.HALF_KM)
print("шар RAW+знімок застосовано до сцен:", done, "| лишились зі старим шаром:", dict(reasons))
