"""Качає малу анотацію GRD (annotation/*-vv-*.xml: geolocationGrid з azimuthTime і swathMerging з межами підсмуг) для сцен точки.
Файли ≈ 1-2 МБ, 4 потоки, повторний запуск пропускає вже скачане.    .venv\\Scripts\\python.exe analysis\\grd_annot.py kerch_bridge"""
from __future__ import annotations
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.auth import TokenProvider  # noqa: E402
from rfi_probe.catalogue import Product  # noqa: E402
from rfi_probe.config import credentials, data_dir  # noqa: E402
from rfi_probe.download import _nodes_url, _root_node  # noqa: E402
from rfi_probe.http import new_session, safe_get  # noqa: E402

loc = sys.argv[1] if len(sys.argv) > 1 else "kerch_bridge"
names = [i["id"] for i in json.loads((ROOT / "web/public/data/images" / loc / "index.json").read_text(encoding="utf-8"))["items"]]
user, pwd = credentials()
sess = new_session(); tok = TokenProvider(user, pwd, sess)
NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")

def one(name: str) -> str:
    meta = json.loads((data_dir() / "images" / name / "product.json").read_text(encoding="utf-8"))
    prod = Product(**{k: meta[k] for k in ("id", "name", "start", "footprint")})
    d = data_dir() / "raw" / name
    have = list(d.glob("annot-*.xml")) if d.exists() else []
    if have:
        return "є"
    lst = safe_get(sess, _nodes_url(prod, [_root_node(prod), "annotation"]) + "/Nodes", token=tok.token()).json().get("result", [])
    fs = [n["Name"] for n in lst if n["Name"].lower().endswith(".xml") and "-vv-" in n["Name"].lower() and NAME_RE.match(n["Name"])]
    if not fs:
        return "нема"
    d.mkdir(parents=True, exist_ok=True)
    url = _nodes_url(prod, [_root_node(prod), "annotation", fs[0]]) + "/$value"
    tmp = d / ("annot-" + fs[0] + ".part")
    with safe_get(sess, url, token=tok.token(), stream=True) as r, open(tmp, "wb") as fh:
        for ch in r.iter_content(65536):
            fh.write(ch)
    os.replace(tmp, d / ("annot-" + fs[0]))
    return "ok"

with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(lambda n: (n, *(lambda: (one(n),))()) if False else (n, one(n)), names))
from collections import Counter
print(Counter(r for _, r in res), "сцен:", len(names))
