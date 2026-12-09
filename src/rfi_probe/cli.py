"""CLI: search / fetch / summarize / inspect.

Безпечні значення за замовчуванням: `fetch` без --yes нічого не завантажує.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from . import catalogue
from .auth import TokenProvider
from .config import MAX_PRODUCTS_PER_RUN, credentials, data_dir
from .download import fetch_rfi_files
from .http import new_session
from .report import summarize
from .rfi_parser import tag_paths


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


def cmd_fetch(args: argparse.Namespace) -> int:
    if args.limit > MAX_PRODUCTS_PER_RUN:
        raise SystemExit(f"--limit не більше {MAX_PRODUCTS_PER_RUN} за один запуск")
    session = new_session()
    items = catalogue.search(session, args.bbox, args.start, args.end, args.limit, args.product)
    print(f"Продуктів до обробки: {len(items)}")
    if not args.yes:
        for p in items:
            print(f"  (dry-run) {p.name}")
        print("Нічого не завантажено. Додай --yes, щоб завантажити RFI-анотації.")
        return 0
    user, pwd = credentials()
    tokens = TokenProvider(user, pwd, session)
    raw = data_dir() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for p in items:
        try:
            files = fetch_rfi_files(session, tokens.token(), p, raw)
            print(f"{p.name}: файлів RFI = {len(files)}")
        except Exception as exc:
            print(f"{p.name}: помилка {type(exc).__name__}: {exc}")
    return 0


MAX_WINDOWS = 60


def cmd_fetch_series(args: argparse.Namespace) -> int:
    """Для кожної локації та кожного вікна (step днів) беремо найранішу сцену, що її накриває."""
    from .locations import load_locations

    all_locs = {l.id: l for l in load_locations()}
    chosen = args.location or list(all_locs)
    unknown = [c for c in chosen if c not in all_locs]
    if unknown:
        raise SystemExit(f"Невідомі локації: {unknown}. Доступні: {sorted(all_locs)}")
    if not 1 <= args.step_days <= 60:
        raise SystemExit("--step-days має бути 1..60")
    windows = []
    d = args.start
    while d < args.end:
        windows.append((d, min(d + timedelta(days=args.step_days), args.end)))
        d += timedelta(days=args.step_days)
    if len(windows) > MAX_WINDOWS:
        raise SystemExit(f"Забагато вікон ({len(windows)}), максимум {MAX_WINDOWS}")

    session = new_session()
    plan: dict[str, catalogue.Product] = {}
    for loc_id in chosen:
        for w_start, w_end in windows:
            found = catalogue.search(session, all_locs[loc_id].bbox(), w_start, w_end, 1, args.product)
            for p in found:
                plan.setdefault(p.id, p)
    products = sorted(plan.values(), key=lambda p: p.start)
    print(f"Локацій: {len(chosen)}, вікон: {len(windows)}, унікальних сцен: {len(products)}")
    if len(products) > args.max_total:
        raise SystemExit(
            f"Сцен {len(products)} > --max-total {args.max_total}. Зменш діапазон або збільш ліміт свідомо."
        )
    if not args.yes:
        for p in products:
            print(f"  (dry-run) {p.start[:10]}  {p.name}")
        print("Нічого не завантажено. Додай --yes.")
        return 0
    user, pwd = credentials()
    tokens = TokenProvider(user, pwd, session)
    raw = data_dir() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for p in products:
        try:
            files = fetch_rfi_files(session, tokens.token(), p, raw)
            print(f"{p.start[:10]} {p.name[:40]}…: файлів RFI = {len(files)}")
        except Exception as exc:
            print(f"{p.name}: помилка {type(exc).__name__}: {exc}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from .config import project_root
    from .export import build_dataset, write_dataset
    from .locations import load_locations

    raw = data_dir() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset(raw, load_locations())
    out = Path(args.out) if args.out else project_root() / "web" / "public" / "data" / "rfi.json"
    write_dataset(dataset, out, project_root())
    print(f"Сцен: {len(dataset['scenes'])}, локацій: {len(dataset['locations'])} -> {out}")
    return 0


def cmd_summarize(_: argparse.Namespace) -> int:
    raw = data_dir() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    out = data_dir() / "out" / "rfi_summary.csv"
    n = summarize(raw, out)
    print(f"Записано рядків: {n} -> {out}")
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


def cmd_inspect(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if path.stat().st_size > 50 * 1024 * 1024:
        raise SystemExit("Файл занадто великий")
    for p, count, sample in tag_paths(path.read_bytes()):
        print(f"{count:>5}  {p}  {sample}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rfi-probe")
    sub = parser.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="знайти продукти (нічого не завантажує)")
    _add_search_args(s)
    s.set_defaults(func=cmd_search)

    f = sub.add_parser("fetch", help="завантажити RFI-анотації (потрібен --yes)")
    _add_search_args(f)
    f.add_argument("--yes", action="store_true", help="підтвердити завантаження")
    f.set_defaults(func=cmd_fetch)

    fs = sub.add_parser("fetch-series", help="ряд сцен для локацій з config/locations.json")
    fs.add_argument("--location", action="append", help="id локації (можна кілька; типово всі)")
    fs.add_argument("--start", type=date.fromisoformat, required=True, help="YYYY-MM-DD (включно)")
    fs.add_argument("--end", type=date.fromisoformat, required=True, help="YYYY-MM-DD (виключно)")
    fs.add_argument("--step-days", type=int, default=7, help="одна сцена на вікно такої довжини")
    fs.add_argument("--product", default="IW_GRDH", choices=sorted(catalogue.PRODUCT_TOKENS))
    fs.add_argument("--max-total", type=int, default=MAX_PRODUCTS_PER_RUN, help="ліміт сцен за запуск")
    fs.add_argument("--yes", action="store_true", help="підтвердити завантаження")
    fs.set_defaults(func=cmd_fetch_series)

    ex = sub.add_parser("export", help="JSON для сайту (web/public/data/rfi.json)")
    ex.add_argument("--out", help="інший шлях (лише всередині проєкту)")
    ex.set_defaults(func=cmd_export)

    sm = sub.add_parser("summarize", help="порахувати зведення в CSV")
    sm.set_defaults(func=cmd_summarize)

    c = sub.add_parser("check-env", help="перевірити .env (без показу пароля)")
    c.set_defaults(func=cmd_check_env)

    i = sub.add_parser("inspect", help="показати структуру тегів XML-файлу")
    i.add_argument("file")
    i.set_defaults(func=cmd_inspect)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
