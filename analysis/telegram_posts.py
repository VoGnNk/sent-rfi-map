"""Збір постів із Telegram-каналів про Кримський (Керченський) міст у CSV. Нічого не аналізує: лише складає сирий матеріал.

Одноразово:   .venv\\Scripts\\python.exe -m pip install telethon
Ключі (my.telegram.org -> API development tools): два рядки TG_API_ID=... і TG_API_HASH=... у файлі .env проєкту (він у .gitignore) або у змінних середовища.
Канали: файл analysis\\channels.txt, по одному на рядок (@name або t.me/name), порожні рядки й # ігноруються.
Запуск:       .venv\\Scripts\\python.exe analysis\\telegram_posts.py --since 2025-01-01
Перший запуск у терміналі попросить номер телефону, код із Telegram (і пароль двоетапної, якщо він є); після цього поряд з'явиться файл
сесії data\\telegram\\session.session, і далі вхід автоматичний. Файл сесії дає доступ до акаунта: нікому не передавати, у git не додавати.
Повторний запуск докачує лише нові пости (позначка останнього id на канал у data\\telegram\\state.json).
Результат: data\\telegram\\posts.csv (канал, id, час UTC, текст, переглядів, посилання, групи ключових слів, яка саме знайдена).
"""
from __future__ import annotations
import argparse, asyncio, csv, datetime as dt, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "telegram"

# Корені слів, регістр не важливий. Групи: BRIDGE (про що пост) і STRIKE (удар/реакція). Календарних дат тут свідомо нема.
BRIDGE = [
    r"кримськ\w*\s+мост\w*", r"кримськ\w*\s+міст\w*", r"крымск\w*\s+мост\w*", r"керченск\w*\s+мост\w*", r"керченськ\w*\s+міст\w*",
    r"міст\w*\s+через\s+протоку", r"мост\w*\s+через\s+пролив", r"керченськ\w*\s+проток\w*", r"керченск\w*\s+пролив\w*",
    r"мост\w*\s+путин\w*", r"міст\w*\s+путін\w*", r"crimean\s+bridge", r"kerch\s+(strait\s+)?bridge", r"crimea\s+bridge", r"kerch\s+strait",
    r"\bкерч\w*", r"\bkerch\b", r"\bтамань\b", r"\bтаман\w*\b", r"\btaman\b", r"\bтузл\w*", r"\btuzla\b",
    r"порт\w*\s+кавказ", r"port\s+kavkaz", r"\bтемрюк\w*", r"\btemryuk\b", r"\bкримськ\w*\s+міст", r"\bкрымск\w*\s+мост",
]
STRIKE = [
    r"вибух\w*", r"взрыв\w*", r"explos\w*", r"приліт\w*", r"прильот\w*", r"прилёт\w*", r"прилет\w*", r"\bудар\w*", r"\batack\w*", r"\bстрик\w*",
    r"\bstrike\w*", r"\battack\w*", r"атак\w*", r"обстріл\w*", r"обстрел\w*", r"пошкодж\w*", r"поврежд\w*", r"damag\w*", r"уражен\w*", r"поражен\w*",
    r"зруйнов\w*", r"разруш\w*", r"destroy\w*", r"пожеж\w*", r"пожар\w*", r"\bfire\b",
    r"дрон\w*", r"бпла", r"\buav\b", r"\bdrone\w*", r"ракет\w*", r"missile\w*", r"storm\s+shadow", r"atacms", r"нептун\w*", r"neptune",
    r"безекіпаж\w*", r"безэкипаж\w*", r"морськ\w*\s+дрон\w*", r"морск\w*\s+дрон\w*", r"naval\s+drone", r"sea\s+baby", r"magura", r"\bмагур\w*",
    r"\bппо\b", r"\bпво\b", r"air\s+defen[cs]e", r"відбит\w+\s+атак", r"отражен\w+\s+атак", r"перекри\w+\s+(кримськ\w*\s+)?міст", r"перекры\w+\s+(крымск\w*\s+)?мост",
    r"рух\s+(по\s+мосту\s+)?зупин\w*", r"движени\w+\s+(по\s+мосту\s+)?(остановлен\w*|приостановлен\w*)", r"bridge\s+closed",
    r"\bреб\b", r"\bрэб\b", r"глушін\w*", r"глушени\w*", r"\bjamming\b", r"\bgps\b", r"перешкод\w*", r"помех\w*",
]
BRIDGE_RE = re.compile("|".join(BRIDGE), re.I)
STRIKE_RE = re.compile("|".join(STRIKE), re.I)


def hits(rx: re.Pattern, text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in rx.finditer(text)})


def read_channels(path: Path) -> list[str]:
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            out.append(re.sub(r"^(https?://)?t\.me/", "", ln).lstrip("@").split("/")[0])
    return out


async def run(a) -> None:
    from telethon import TelegramClient
    sys.path.insert(0, str(ROOT / "src"))
    from rfi_probe.config import load_env_file
    load_env_file(ROOT / ".env")  # TG_API_ID і TG_API_HASH можна тримати в .env поряд з рештою ключів
    api_id, api_hash = os.environ.get("TG_API_ID"), os.environ.get("TG_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Нема TG_API_ID / TG_API_HASH у змінних середовища (my.telegram.org -> API development tools).")
    OUT.mkdir(parents=True, exist_ok=True)
    since = dt.datetime.fromisoformat(a.since).replace(tzinfo=dt.timezone.utc)
    state_f = OUT / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    csv_f = OUT / "posts.csv"
    new_file = not csv_f.exists()
    cols = ["channel", "id", "date_utc", "text", "views", "link", "bridge_hits", "strike_hits", "has_strike"]
    chans = read_channels(Path(a.channels))
    async with TelegramClient(str(OUT / "session"), int(api_id), api_hash, flood_sleep_threshold=300) as client:
        with open(csv_f, "a", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            if new_file:
                w.writerow(cols)
            for ch in chans:
                last = state.get(ch, 0); scanned = kept = 0; top = last
                try:
                    # від нових до старих; зупиняємось, коли дійшли до вже забраного id або до дати --since
                    async for m in client.iter_messages(ch, min_id=last):
                        if m.date < since:
                            break
                        scanned += 1; top = max(top, m.id)
                        text = (m.message or "").strip()
                        if not text:
                            continue
                        b = hits(BRIDGE_RE, text)
                        if not b:
                            continue
                        s = hits(STRIKE_RE, text)
                        kept += 1
                        w.writerow([ch, m.id, m.date.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), text.replace("\r", " "),
                                    m.views or "", f"https://t.me/{ch}/{m.id}", "; ".join(b), "; ".join(s), int(bool(s))])
                    state[ch] = top
                    print(f"{ch}: переглянуто {scanned}, збережено {kept}")
                except Exception as e:  # приватний, закритий або неіснуючий канал не зупиняє решту
                    print(f"{ch}: пропущено ({type(e).__name__}: {e})")
                state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Готово:", csv_f)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01", help="найстаріша дата постів (YYYY-MM-DD)")
    ap.add_argument("--channels", default=str(Path(__file__).with_name("channels.txt")))
    asyncio.run(run(ap.parse_args()))
