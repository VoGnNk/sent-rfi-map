"""Ширший збір із Telegram: будь-яка активність у наших районах (удари, дрони, ППО, радари, РЕБ, тривоги, операції).

Запуск:  .venv\\Scripts\\python.exe -X utf8 analysis\\telegram_activity.py
Вхід той самий, що в telegram_posts.py (ключі з .env, файл сесії в data\\telegram). Старі posts.csv і state.json не змінюються.
Канали: analysis\\channels.txt і analysis\\channels_wide.txt. Можна зупинити Ctrl+C будь-коли: наступний запуск продовжить з того ж місця.
Результат у data\\telegram: activity.csv (пости з місцями й темами) і activity_total.json (скільки всього постів канал написав за місяць,
щоб порівнювати частки, а не кількість: канали з часом пишуть частіше).
"""
from __future__ import annotations
import argparse, asyncio, csv, datetime as dt, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "telegram"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "analysis")]
from rfi_probe.tgwords import classify, keep  # noqa: E402
from telegram_posts import read_channels  # noqa: E402

COLS = ["channel", "id", "date_utc", "places", "topics", "views", "forwards", "link", "text"]
BATCH = 500


def save(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def row(ch: str, m) -> list | None:
    text = (m.message or "").strip()
    places, topics = classify(text)
    if not text or not keep(places, topics):
        return None
    return [ch, m.id, m.date.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), ";".join(places), ";".join(topics), m.views or "",
            m.forwards or "", f"https://t.me/{ch}/{m.id}", text.replace("\r", " ")]


async def collect(client, ch: str, since: dt.datetime, out: Path, state: dict, total: dict) -> tuple[int, int]:
    """Від старих до нових. Кожні BATCH постів записуємо рядки, а потім позначку, тож обрив нічого не губить."""
    rows, seen, kept, last, t0 = [], 0, 0, state.get(ch, 0), time.time()
    months = total.setdefault(ch, {})

    def flush() -> None:
        nonlocal rows
        new = not (out / "activity.csv").exists()
        with open(out / "activity.csv", "a", encoding="utf-8-sig" if new else "utf-8", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(COLS)
            w.writerows(rows)
        rows = []
        state[ch] = last
        save(out / "activity_state.json", state)
        save(out / "activity_total.json", total)

    start = {"min_id": last} if last else {"offset_date": since}
    async for m in client.iter_messages(ch, reverse=True, **start):
        if m.date < since:
            continue
        seen += 1
        last = max(last, m.id)
        k = m.date.strftime("%Y-%m")
        months[k] = months.get(k, 0) + 1
        r = row(ch, m)
        if r:
            rows.append(r)
            kept += 1
        if seen % BATCH == 0:
            flush()
            if seen % 5000 == 0:
                print(f"  {ch}: {m.date:%Y-%m-%d}, переглянуто {seen}, збережено {kept}, {time.time() - t0:.0f} с", flush=True)
    flush()
    return seen, kept


async def main(a) -> None:
    from telethon import TelegramClient
    from rfi_probe.config import load_env_file
    load_env_file(ROOT / ".env")
    if not os.environ.get("TG_API_ID") or not os.environ.get("TG_API_HASH"):
        sys.exit("Нема TG_API_ID / TG_API_HASH у файлі .env.")
    OUT.mkdir(parents=True, exist_ok=True)
    load = lambda n: json.loads((OUT / n).read_text(encoding="utf-8")) if (OUT / n).exists() else {}
    state, total = load("activity_state.json"), load("activity_total.json")
    chans = a.only or list(dict.fromkeys(c for f in ("channels.txt", "channels_wide.txt") for c in read_channels(ROOT / "analysis" / f)))
    chans.sort(key=lambda c: c == "KrymskiiMost")  # найбільший канал наприкінці
    since = dt.datetime.fromisoformat(a.since).replace(tzinfo=dt.timezone.utc)
    async with TelegramClient(str(OUT / "session"), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"], flood_sleep_threshold=300) as client:
        for i, ch in enumerate(chans, 1):
            print(f"[{i}/{len(chans)}] {ch}", flush=True)
            try:
                seen, kept = await collect(client, ch, since, OUT, state, total)
                print(f"  готово: переглянуто {seen}, збережено {kept}", flush=True)
            except Exception as e:  # закритий або неіснуючий канал не зупиняє решту
                print(f"  пропущено ({type(e).__name__}: {e})", flush=True)
    print("Готово:", OUT / "activity.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01", help="найстаріша дата постів (РРРР-ММ-ДД)")
    ap.add_argument("--only", nargs="*", help="лише ці канали")
    try:
        asyncio.run(main(ap.parse_args()))
    except KeyboardInterrupt:
        print("\nЗупинено. Запусти ще раз, і збір продовжиться.")
