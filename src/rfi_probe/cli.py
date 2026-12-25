"""CLI: search / fetch-images / fetch-timeline / analyze-images / export / check-env.

Безпечні значення за замовчуванням: команди завантаження без --yes нічого не качають.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from . import catalogue
from .auth import TokenProvider
from .config import credentials, data_dir
from .http import new_session


def _bbox(text: str) -> tuple[float, float, float, float]:
    parts = [float(p) for p in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("bbox: min_lon,min_lat,max_lon,max_lat")
    return tuple(parts)  # type: ignore[return-value]


def _add_search_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--bbox", type=_bbox, default=catalogue.CRIMEA_BBOX,
                   help="min_lon,min_lat,max_lon,max_lat (типово: Крим)")
    p.add_argument("--start", type=date.fromisoformat, required=True, help="YYYY-MM-DD (включно)")
    p.add_argument("--end", type=date.fromisoformat, required=True, help="YYYY-MM-DD (виключно)")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--product", default="IW_GRDH", choices=sorted(catalogue.PRODUCT_TOKENS))


def cmd_search(args: argparse.Namespace) -> int:
    session = new_session()
    items = catalogue.search(session, args.bbox, args.start, args.end, args.limit, args.product)
    for p in items:
        print(f"{p.start[:19]}  {p.name}")
    print(f"Знайдено: {len(items)}")
    return 0


def _one_location(loc_id: str):
    from .locations import load_locations

    locs = {l.id: l for l in load_locations()}
    if loc_id not in locs:
        raise SystemExit(f"Невідома точка {loc_id!r}. Доступні: {sorted(locs)}")
    return locs[loc_id]


def cmd_fetch_images(args: argparse.Namespace) -> int:
    """Знімки (GRD tiff, ≈1 ГБ кожен) навколо точки за діапазон дат. Без --yes лише список."""
    from .download import fetch_measurement, list_measurement

    loc = _one_location(args.location)
    session = new_session()
    products = catalogue.search(session, loc.bbox(args.bbox_half_deg), args.start, args.end, args.limit, args.product)
    print(f"Сцен над {loc.name}: {len(products)}")
    total = 0
    plan = []
    for p in products:
        found = list_measurement(session, None, p, args.pol)
        size = found[1] if found else 0
        total += size
        plan.append((p, size))
        print(f"  {p.start[:19]}  {size / 1024**3:5.2f} ГБ  {p.name}")
    print(f"Разом ≈ {total / 1024**3:.1f} ГБ")
    if len(plan) > args.max_total:
        raise SystemExit(f"Сцен {len(plan)} > --max-total {args.max_total}")
    if not args.yes:
        print("Нічого не завантажено. Додай --yes.")
        return 0
    user, pwd = credentials()
    tokens = TokenProvider(user, pwd, session)
    img_dir = data_dir() / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    for p, _ in plan:
        try:
            path = fetch_measurement(session, tokens, p, img_dir, args.pol)
            print(f"OK  {p.start[:10]}  {path.name}")
        except Exception as exc:
            print(f"ПОМИЛКА {p.name}: {type(exc).__name__}: {exc}")
    return 0


def _hours(text: str) -> tuple[int, int]:
    try:
        a, b = (int(x) for x in text.split("-"))
    except ValueError:
        raise SystemExit("--hours має вигляд 0-6 (UTC, від включно до виключно)")
    if not (0 <= a < b <= 24):
        raise SystemExit("--hours: 0 <= від < до <= 24")
    return a, b


def cmd_fetch_timeline(args: argparse.Namespace) -> int:
    """Одна сцена на вікно (типово 14 днів) за довгий період: ряд у часі для однієї точки."""
    import shutil

    from .download import fetch_measurement, list_measurement

    loc = _one_location(args.location)
    h0, h1 = _hours(args.hours)
    if not (1 <= args.workers <= 4 and 0 <= args.worker < args.workers):
        raise SystemExit("--workers 1..4 і 0 <= --worker < --workers (ліміт Copernicus: 4 з'єднання)")
    if not 1 <= args.step_days <= 60:
        raise SystemExit("--step-days має бути 1..60")
    windows = []
    d = args.start
    while d < args.end:
        windows.append((d, min(d + timedelta(days=args.step_days), args.end)))
        d += timedelta(days=args.step_days)
    if len(windows) > 120:
        raise SystemExit("Забагато вікон (>120)")

    session = new_session()
    plan: dict[str, catalogue.Product] = {}
    skipped = 0
    for w_start, w_end in windows:
        found = catalogue.search(session, loc.bbox(), w_start, w_end, 30, args.product)
        cand = [p for p in found if h0 <= int(p.start[11:13]) < h1]
        if cand:
            plan.setdefault(cand[0].id, cand[0])
        else:
            skipped += 1
    products = sorted(plan.values(), key=lambda p: p.start)
    total = 0
    sizes = {}
    for p in products:
        found = list_measurement(session, None, p, args.pol)
        sizes[p.id] = found[1] if found else 0
        total += sizes[p.id]
    print(f"Точка: {loc.name}. Вікон: {len(windows)}, без сцени у вікні (фільтр {h0}-{h1} UTC): {skipped}")
    print(f"Сцен до завантаження: {len(products)}, разом ≈ {total / 1024**3:.1f} ГБ")
    for p in products:
        print(f"  {p.start[:10]} {p.name[:3]} {p.start[11:16]} {sizes[p.id] / 1024**3:4.2f} ГБ")
    if len(products) > args.max_total:
        raise SystemExit(f"Сцен {len(products)} > --max-total {args.max_total}")
    free = shutil.disk_usage(data_dir()).free
    if free - total < args.min_free_gb * 1024**3:
        raise SystemExit(
            f"Бракує місця: вільно {free / 1024**3:.0f} ГБ, потрібно {total / 1024**3:.0f} + запас {args.min_free_gb}"
        )
    if not args.yes:
        print("Нічого не завантажено. Додай --yes.")
        return 0
    user, pwd = credentials()
    tokens = TokenProvider(user, pwd, session)
    img_dir = data_dir() / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    # Паралельність без зіткнень: кожен воркер бере кожну N-ту сцену зі спільного списку.
    mine = products[args.worker :: args.workers]
    print(f"Воркер {args.worker + 1}/{args.workers}: сцен {len(mine)}", flush=True)
    ok = 0
    for i, p in enumerate(mine, 1):
        try:
            fetch_measurement(session, tokens, p, img_dir, args.pol)
            ok += 1
            print(f"[{i}/{len(mine)}] OK  {p.start[:10]} {p.name[:3]}", flush=True)
        except Exception as exc:
            print(f"[{i}/{len(mine)}] ПОМИЛКА {p.start[:10]} {type(exc).__name__}: {exc}", flush=True)
    print(f"Готово: {ok} із {len(mine)}", flush=True)
    return 0


def cmd_analyze_images(args: argparse.Namespace) -> int:
    """Для вже завантажених знімків: вирізка навколо точки + перевищення шуму + метрики."""
    from . import pipeline

    loc = _one_location(args.location)
    img_dir = data_dir() / "images"
    dirs = sorted(p for p in img_dir.iterdir() if p.is_dir()) if img_dir.is_dir() else []
    for prod_dir in dirs:
        if not (prod_dir / "product.json").is_file() or not pipeline._tiffs(prod_dir):
            continue
        if args.only and args.only not in prod_dir.name:
            continue
        res = pipeline.analyze_scene(prod_dir, [loc], args.half_km, args.force, args.min_inside)[loc.id]
        print(f"{prod_dir.name[:3]} {prod_dir.name[17:25]}: {res}")
    n = pipeline.write_index(loc, args.half_km)
    print(f"Знімків у індексі {loc.id}: {n}")
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    """Усе разом для багатьох точок: план, завантаження, аналіз, звіт ESA, видалення tiff, індекс."""
    from . import pipeline
    from .locations import load_locations

    locs = load_locations()
    if args.location:
        known = {l.id for l in locs}
        bad = [x for x in args.location if x not in known]
        if bad:
            raise SystemExit(f"Невідомі точки: {bad}. Доступні: {sorted(known)}")
        locs = [l for l in locs if l.id in set(args.location)]
    if not 1 <= args.workers <= 4:
        raise SystemExit("--workers 1..4 (ліміт Copernicus: 4 з'єднання)")
    if not 1 <= args.step_days <= 60:
        raise SystemExit("--step-days 1..60")
    print(f"Точок: {len(locs)}; період {args.start}..{args.end}, крок {args.step_days} дн, "
          f"години {args.hours} UTC, потоків {args.workers}, "
          f"tiff {'лишаю' if args.keep_tiff else 'видаляю після аналізу'}", flush=True)
    return pipeline.run(
        locs, args.start, args.end, args.step_days, _hours(args.hours), args.workers, args.min_free_gb,
        not args.keep_tiff, args.half_km, args.pol, args.product, args.replan,
        log=lambda m: print(m, flush=True),
    )


def cmd_fetch_events(args: argparse.Namespace) -> int:
    """Події навколо точки: FIRMS (теплові аномалії) і ACLED -> web/public/data/events/<точка>.json."""
    import json

    from . import events
    from .config import project_root

    loc = _one_location(args.location)
    session = new_session()
    out = project_root() / "web" / "public" / "data" / "events"
    prev = out / f"{loc.id}.json"
    result: dict = {"location": loc.id, "start": args.start.isoformat(), "end": args.end.isoformat(),
                    "firms_radius_km": args.firms_km, "acled_radius_km": args.acled_km,
                    "firms_source": "VIIRS NOAA-20 (SP+NRT), без низької впевненості", "firms_daily": [],
                    "acled": [], "acled_note": ""}
    if prev.is_file():  # джерела, яких не просили, лишаємо з попереднього запису
        old = json.loads(prev.read_text(encoding="utf-8"))
        for k in ("firms_daily",) if "firms" not in args.sources else ():
            result[k] = old.get(k, [])
        if "acled" not in args.sources:
            result["acled"], result["acled_note"] = old.get("acled", []), old.get("acled_note", "")
    if "firms" in args.sources:
        rows = events.fetch_firms(session, loc.lat, loc.lon, args.start, args.end, args.firms_km)
        result["firms_daily"] = events.firms_daily(rows)
        print(f"FIRMS: детекцій {len(rows)}, днів з детекціями {len(result['firms_daily'])}")
    if "acled" in args.sources:
        result["acled"] = events.fetch_acled(session, loc.lat, loc.lon, args.start, args.end, args.acled_km)
        result["acled_note"] = "Безкоштовний акаунт ACLED бачить лише події старше 12 місяців."
        print(f"ACLED: подій {len(result['acled'])}")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{loc.id}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Записано -> {out / (loc.id + '.json')}")
    return 0


def cmd_fetch_firms_all(args: argparse.Namespace) -> int:
    """FIRMS для ВСІХ точок одним великим запитом по території (економить квоту), потім розкладає за точками."""
    import json

    from . import events
    from .config import project_root
    from .locations import load_locations

    locs = load_locations()
    pad = args.firms_km / 111.0 + 0.1
    area = (min(l.lon for l in locs) - pad, min(l.lat for l in locs) - pad,
            max(l.lon for l in locs) + pad, max(l.lat for l in locs) + pad)
    print(f"Територія {area}; період {args.start}..{args.end}", flush=True)
    rows = events.fetch_firms_area(new_session(), area, args.start, args.end)
    print(f"Усього детекцій на території: {len(rows)}", flush=True)
    out = project_root() / "web" / "public" / "data" / "events"
    out.mkdir(parents=True, exist_ok=True)
    for loc in locs:
        mine = [r for r in rows if events.haversine_km(loc.lat, loc.lon, r["lat"], r["lon"]) <= args.firms_km]
        path = out / f"{loc.id}.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "location": loc.id, "acled": [], "acled_note": "", "acled_radius_km": 60.0}
        data.update({"start": args.start.isoformat(), "end": args.end.isoformat(), "firms_radius_km": args.firms_km,
                     "firms_source": "VIIRS NOAA-20 (SP+NRT), без низької впевненості",
                     "firms_daily": events.firms_daily(mine)})
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  {loc.id:20s} детекцій {len(mine):5d}, днів {len(data['firms_daily'])}", flush=True)
    return 0


def cmd_clean_overlays(_: argparse.Namespace) -> int:
    """Очищений шар: віднімає звичайний для місця і треку надлишок; додає clean/overlay_clean у кеш і index.json."""
    from . import clean

    return clean.clean_all(log=lambda m: print(m, flush=True))


def cmd_fetch_weather(_: argparse.Namespace) -> int:
    """Погода (вітер, опади) у момент кожного знімка -> web/public/data/weather/<точка>.json."""
    import json
    from datetime import datetime, timedelta

    from . import events
    from .config import project_root
    from .locations import load_locations

    root = project_root() / "web" / "public" / "data"
    out = root / "weather"
    out.mkdir(parents=True, exist_ok=True)
    session = new_session()
    last_ok = date.today() - timedelta(days=3)  # архів Open-Meteo відстає на 2-3 дні
    for loc in load_locations():
        idx = root / "images" / loc.id / "index.json"
        if not idx.is_file():
            continue
        items = json.loads(idx.read_text(encoding="utf-8"))["items"]
        days = [datetime.fromisoformat(i["start"].replace("Z", "+00:00")).date() for i in items]
        wx = events.fetch_weather(session, loc.lat, loc.lon, min(days), min(max(days), last_ok))
        times = {t: k for k, t in enumerate(wx["time"])}
        by_scene = {}
        for it in items:
            t = datetime.fromisoformat(it["start"].replace("Z", "+00:00"))
            k = times.get(t.strftime("%Y-%m-%dT%H:00"))
            if k is None or wx["wind"][k] is None:
                continue
            rain3 = sum(x or 0 for x in wx["rain"][max(0, k - 2):k + 1])
            by_scene[it["id"]] = {"wind": round(wx["wind"][k], 1), "rain3h": round(rain3, 1)}
        (out / f"{loc.id}.json").write_text(json.dumps({"source": "ERA5 через Open-Meteo", "by_scene": by_scene},
                                                       ensure_ascii=False), encoding="utf-8")
        print(f"{loc.id:20s} знімків із погодою {len(by_scene)} з {len(items)}", flush=True)
    return 0


def cmd_detect_stack(args: argparse.Namespace) -> int:
    """Новий детектор: перевищення відносно звичайного рівня пікселя на цьому треку (стек знімків точки)."""
    from . import stack

    loc = _one_location(args.location)
    if not args.no_windows:
        print(f"Нових вікон: {stack.build_windows(loc, log=lambda m: print(m, flush=True))}", flush=True)
    stack.detect(loc, log=lambda m: print(m, flush=True))
    return 0


def cmd_slc_overlay(args: argparse.Namespace) -> int:
    """Шар завад за SLC для дат зі скачаними комплексними даними (після detect-stack)."""
    from . import slc_overlay

    loc = _one_location(args.location)
    n = slc_overlay.apply(loc, log=lambda m: print(m, flush=True))
    print(f"Знімків із шаром за SLC: {n}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """Точки + контури завантажених сцен для вкладки «Карта» (web/public/data/scenes.json)."""
    from .config import project_root
    from .export import build_scenes, write_dataset
    from .locations import load_locations

    dataset = build_scenes(data_dir() / "images", load_locations())
    out = Path(args.out) if args.out else project_root() / "web" / "public" / "data" / "scenes.json"
    write_dataset(dataset, out, project_root())
    print(f"Сцен: {len(dataset['scenes'])}, точок: {len(dataset['points'])} -> {out}")
    return 0


def _mask_email(value: str) -> str:
    if "@" not in value:
        return f"<без @, довжина {len(value)}>"
    name, _, domain = value.partition("@")
    return f"{name[:1]}***@{domain}"


def cmd_check_env(_: argparse.Namespace) -> int:
    """Діагностика .env без виведення пароля та повного email."""
    import os

    from .config import load_env_file, project_root

    env_path = project_root() / ".env"
    print(f".env існує: {env_path.is_file()}")
    load_env_file(env_path)
    user = os.environ.get("CDSE_USERNAME", "")
    pwd = os.environ.get("CDSE_PASSWORD", "")
    print(f"Логін: {_mask_email(user)} (довжина {len(user)})")
    print(f"  схожий на шаблон: {user == 'your-email@example.com'}")
    print(f"  пробіли на краях: {user != user.strip()}")
    print(f"  лише ASCII: {user.isascii()}")
    print(f"Пароль: довжина {len(pwd)}")
    print(f"  шаблон 'change-me': {pwd == 'change-me'}")
    print(f"  пробіли на краях: {pwd != pwd.strip()}")
    print(f"  лапки на краях: {pwd[:1] in ('\"', chr(39))} / {pwd[-1:] in ('\"', chr(39))}")
    print(f"  лише ASCII (не кирилиця): {pwd.isascii()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rfi-probe")
    sub = parser.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="знайти продукти (нічого не завантажує)")
    _add_search_args(s)
    s.set_defaults(func=cmd_search)

    fi = sub.add_parser("fetch-images", help="знімки GRD (≈1 ГБ кожен) навколо точки")
    fi.add_argument("--location", required=True)
    fi.add_argument("--start", type=date.fromisoformat, required=True)
    fi.add_argument("--end", type=date.fromisoformat, required=True)
    fi.add_argument("--pol", default="VV", choices=["VV", "VH"])
    fi.add_argument("--limit", type=int, default=20)
    fi.add_argument("--bbox-half-deg", type=float, default=0.05,
                    help="півсторона bbox пошуку навколо точки в градусах (збільш, щоб ловити сцени, що лише зачіпають вікно)")
    fi.add_argument("--max-total", type=int, default=12, help="ліміт сцен за запуск")
    fi.add_argument("--product", default="IW_GRDH", choices=sorted(catalogue.PRODUCT_TOKENS))
    fi.add_argument("--yes", action="store_true")
    fi.set_defaults(func=cmd_fetch_images)

    ft = sub.add_parser("fetch-timeline", help="ряд знімків у часі: одна сцена на вікно")
    ft.add_argument("--location", required=True)
    ft.add_argument("--start", type=date.fromisoformat, required=True)
    ft.add_argument("--end", type=date.fromisoformat, required=True)
    ft.add_argument("--step-days", type=int, default=14)
    ft.add_argument("--hours", default="0-6",
                    help="UTC-години початку зйомки, напр. 0-6 (ранковий прохід), 12-24; 0-24 = будь-які")
    ft.add_argument("--pol", default="VV", choices=["VV", "VH"])
    ft.add_argument("--product", default="IW_GRDH", choices=sorted(catalogue.PRODUCT_TOKENS))
    ft.add_argument("--workers", type=int, default=1, help="скільки паралельних завантажень (1..4)")
    ft.add_argument("--worker", type=int, default=0, help="номер цього воркера (0..workers-1)")
    ft.add_argument("--max-total", type=int, default=60)
    ft.add_argument("--min-free-gb", type=float, default=15.0, help="скільки ГБ лишити вільними")
    ft.add_argument("--yes", action="store_true")
    ft.set_defaults(func=cmd_fetch_timeline)

    an = sub.add_parser("analyze-images", help="вже скачані знімки -> вирізка + перевищення шуму для однієї точки")
    an.add_argument("--location", required=True)
    an.add_argument("--half-km", type=float, default=20.0)
    an.add_argument("--force", action="store_true", help="перерахувати навіть уже оброблені знімки")
    an.add_argument("--min-inside", type=float, default=0.25, help="мінімальна частка вікна всередині сцени (0..1)")
    an.add_argument("--only", help="обробити лише сцени, у назві яких є цей рядок")
    an.set_defaults(func=cmd_analyze_images)

    ra = sub.add_parser("run-all", help="ВСЕ для багатьох точок: скачати, проаналізувати, видалити tiff (відновлюється)")
    ra.add_argument("--location", action="append", help="id точки (можна кілька; типово всі з config/locations.json)")
    ra.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
    ra.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 10), help="виключно")
    ra.add_argument("--step-days", type=int, default=14)
    ra.add_argument("--hours", default="0-12", help="UTC-години початку зйомки; 0-12 = ранкові проходи")
    ra.add_argument("--workers", type=int, default=3, help="паралельних завантажень (1..4)")
    ra.add_argument("--min-free-gb", type=float, default=15.0)
    ra.add_argument("--half-km", type=float, default=20.0)
    ra.add_argument("--pol", default="VV", choices=["VV", "VH"])
    ra.add_argument("--product", default="IW_GRDH", choices=sorted(catalogue.PRODUCT_TOKENS))
    ra.add_argument("--keep-tiff", action="store_true", help="не видаляти tiff після аналізу")
    ra.add_argument("--replan", action="store_true", help="заново скласти план сцен (ігнорувати data/plan.json)")
    ra.set_defaults(func=cmd_run_all)

    fe = sub.add_parser("fetch-events", help="події навколо точки: NASA FIRMS і ACLED (лише читання)")
    fe.add_argument("--location", required=True)
    fe.add_argument("--start", type=date.fromisoformat, required=True)
    fe.add_argument("--end", type=date.fromisoformat, required=True, help="виключно")
    fe.add_argument("--sources", nargs="+", choices=["firms", "acled"], default=["firms", "acled"])
    fe.add_argument("--firms-km", type=float, default=25.0)
    fe.add_argument("--acled-km", type=float, default=60.0)
    fe.set_defaults(func=cmd_fetch_events)

    fa = sub.add_parser("fetch-firms-all", help="FIRMS для всіх точок одним запитом по території")
    fa.add_argument("--start", type=date.fromisoformat, required=True)
    fa.add_argument("--end", type=date.fromisoformat, required=True, help="виключно")
    fa.add_argument("--firms-km", type=float, default=25.0)
    fa.set_defaults(func=cmd_fetch_firms_all)

    co = sub.add_parser("clean-overlays", help="очищений шар (мінус статика треку) для всіх знімків")
    co.set_defaults(func=cmd_clean_overlays)

    fw = sub.add_parser("fetch-weather", help="вітер і опади в момент кожного знімка (Open-Meteo/ERA5, без ключа)")
    fw.set_defaults(func=cmd_fetch_weather)

    ds = sub.add_parser("detect-stack", help="детектор по стеку знімків точки (потрібні скачані tiff)")
    ds.add_argument("--location", required=True)
    ds.add_argument("--no-windows", action="store_true", help="не вирізати вікна з tiff, взяти з кешу")
    ds.set_defaults(func=cmd_detect_stack)

    so = sub.add_parser("slc-overlay", help="шар завад за SLC для дат зі скачаними SLC (після detect-stack)")
    so.add_argument("--location", required=True)
    so.set_defaults(func=cmd_slc_overlay)

    ex = sub.add_parser("export", help="точки і контури завантажених сцен (web/public/data/scenes.json)")
    ex.add_argument("--out", help="інший шлях (лише всередині проєкту)")
    ex.set_defaults(func=cmd_export)

    c = sub.add_parser("check-env", help="перевірити .env (без показу пароля)")
    c.set_defaults(func=cmd_check_env)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
