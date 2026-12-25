"""Докачує проходи Sentinel-1 над Кримським мостом біля ночей з ударами (data/telegram/events.csv), яких у нас ще нема.

Які ночі: якщо в events.csv є хоч одна позначка manual_ok (1/yes/так), беруться тільки позначені; інакше всі з attack=bridge.
Для кожної ночі шукаються проходи від 12 год до неї до 36 год після (за UTC). Далі для нових дат: знімок GRD -> картинка на сайт
(rfi-probe analyze-images) -> RAW-ознаки (collect_all.py --no-slc). Великі GeoTIFF після обробки видаляються (--keep-tiff лишає).

    .venv\\Scripts\\python.exe -X utf8 analysis\\events_download.py            # лише список і обсяг, нічого не качає
    .venv\\Scripts\\python.exe -X utf8 analysis\\events_download.py --yes      # скачати й обробити
"""
from __future__ import annotations
import argparse, csv, datetime as dt, json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe import catalogue  # noqa: E402
from rfi_probe.auth import TokenProvider  # noqa: E402
from rfi_probe.config import credentials, data_dir  # noqa: E402
from rfi_probe.download import fetch_measurement, list_measurement  # noqa: E402
from rfi_probe.http import new_session  # noqa: E402
from rfi_probe.locations import load_locations  # noqa: E402

LOC = "kerch_bridge"


def nights(path: Path) -> list[dt.date]:
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
    ok = [r for r in rows if r["manual_ok"].strip().lower() in ("1", "yes", "y", "так", "+")]
    return [dt.date.fromisoformat(r["night"]) for r in (ok or [r for r in rows if r["attack"] == "bridge"])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="справді завантажувати")
    ap.add_argument("--keep-tiff", action="store_true")
    ap.add_argument("--min-free-gb", type=float, default=15.0)
    a = ap.parse_args()
    loc = next(l for l in load_locations() if l.id == LOC)
    index = ROOT / "web/public/data/images" / LOC / "index.json"
    have = {i["start"][:10] for i in json.loads(index.read_text(encoding="utf-8"))["items"]}
    session = new_session()
    want = {}
    ns = nights(data_dir() / "telegram" / "events.csv")
    for n in ns:
        base = dt.datetime.combine(n, dt.time(), dt.timezone.utc)
        for p in catalogue.search(session, loc.bbox(0.05), n - dt.timedelta(days=1), n + dt.timedelta(days=2), 20):
            t = dt.datetime.fromisoformat(p.start.replace("Z", "+00:00"))
            if base - dt.timedelta(hours=12) <= t <= base + dt.timedelta(hours=36) and p.start[:10] not in have:
                want[p.name] = p
    plan = sorted(want.values(), key=lambda p: p.start)
    total = sum((list_measurement(session, None, p, "VV") or ("", 0))[1] for p in plan) / 1024 ** 3
    print(f"ночей: {len(ns)} | нових проходів: {len(plan)} | GRD ≈ {total:.1f} ГБ, плюс RAW ≈ {0.9 * len({p.start[:10] for p in plan}):.1f} ГБ")
    for p in plan:
        print("  ", p.start[:19], p.name)
    if not plan or not a.yes:
        if plan:
            print("Нічого не завантажено. Додай --yes.")
        return 0
    user, pwd = credentials()
    tokens = TokenProvider(user, pwd, session)
    img_dir = data_dir() / "images"
    done_dates = set()
    for p in plan:
        if shutil.disk_usage(img_dir).free / 1024 ** 3 < a.min_free_gb:
            print("Мало місця на диску, зупиняюсь."); break
        try:
            tiff = Path(fetch_measurement(session, tokens, p, img_dir, "VV"))
            subprocess.run([sys.executable, "-m", "rfi_probe.cli", "analyze-images", "--location", LOC, "--only", p.name], check=True)
            done_dates.add(p.start[:10].replace("-", ""))
            if not a.keep_tiff:
                tiff.unlink(missing_ok=True)
            print("OK ", p.start[:10])
        except Exception as e:
            print(f"ПОМИЛКА {p.name}: {type(e).__name__}: {e}")
    if done_dates:
        subprocess.run([sys.executable, str(ROOT / "analysis/collect_all.py"), LOC, "--no-slc", "--only", ",".join(sorted(done_dates))], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
