"""Щоденне оновлення однією командою: нові пости Telegram -> таблиця ночей -> (за прапором) нові знімки й RAW.

    .venv\\Scripts\\python.exe -X utf8 analysis\\daily.py               # пости й таблиця, про знімки лише звіт
    .venv\\Scripts\\python.exe -X utf8 analysis\\daily.py --download    # ще й завантажити нові проходи

Потрібні: вхід у Telegram, виконаний один раз вручну (data\\telegram\\session.session), і ключі в .env.
За розкладом можна запускати планувальником Windows (schtasks) або cron на сервері. Нічого не публікує і не пушить.
Файл сесії й .env на сторонній сервер копіювати лише свідомо: сесія дає повний доступ до акаунта Telegram.
"""
from __future__ import annotations
import datetime as dt, subprocess, sys
from pathlib import Path

A = Path(__file__).resolve().parent


def step(*args: str) -> None:
    print(f"== {dt.datetime.now():%H:%M:%S} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, "-X", "utf8", str(A / args[0]), *args[1:]], check=True, stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    if not (A.parent / "data/telegram/session.session").exists():
        sys.exit("Нема сесії Telegram: спершу один раз запусти analysis\\telegram_posts.py вручну.")
    step("telegram_posts.py")
    step("telegram_events.py")
    step("events_download.py", *(["--yes"] if "--download" in sys.argv else []))
