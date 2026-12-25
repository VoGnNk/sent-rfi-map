"""З data/telegram/posts.csv складає відсортовані пости та таблицю «ночей» з повідомленнями про удари біля Кримського мосту.

Ніч: місцевий кримський час (UTC+3) + 6 год, тобто пости з 18:00 попереднього дня до 18:00 відносяться до однієї дати.
Рівні (рахуються лише канали, не чати):
  A  про сам міст є слова про влучання / вибухи щонайменше у 3 каналах (кандидат на удар по мосту);
  B  те саме у 2 каналах;
  C  вибухи / удари в Керчі, Тамані, на переправі (без мосту) щонайменше у 2 каналах.
Це автоматичний відбір за словами, а НЕ підтвердження: пости переказують одне одного, трапляються спогади про старі удари та чутки.
Колонки manual_ok і note лишені порожніми для ручної перевірки. Вихід: data/telegram/posts_sorted.csv, events.csv.
    .venv\\Scripts\\python.exe -X utf8 analysis\\telegram_events.py
"""
from __future__ import annotations
import collections, csv, datetime as dt, re
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "data" / "telegram"
CHATS = {"KrymskiiMost"}
BRIDGE = re.compile(r"(крымск|кримськ|керченск|керченськ)\w*\s+(мост|міст)\w*|(мост|міст)\w*\s+(через\s+(керченск|керченськ)\w*|путин|путін)|(crimean|kerch|crimea)\s+(strait\s+)?bridge", re.I)
AREA = re.compile(r"керч|kerch|таман|taman|тузл|tuzla|порт\w*\s+кавказ|port\s+kavkaz|переправ", re.I)
HIT = re.compile(r"взрыв|вибух|explos|прил[её]т|приліт|прильот|попадани|влучанн|удар\w*\s+по|атакова|уражен|поражен|поврежден|пошкоджен|strike|struck|\bhit\b|damaged", re.I)
CLOSED = re.compile(r"(мост|міст)[^.!\n]{0,60}(перекры|перекри|приостановлен|зупинен|остановлен|закрыт|closed)|(перекрыт\w*|перекрит\w*|приостановлен\w*)[^.!\n]{0,60}(мост|міст)", re.I)
# «наживо»: пост уночі чи вранці (20:00-10:00 за кримським часом) про вибухи, які чути зараз; відсіює пізніші огляди й аналітику
LIVE = re.compile(r"(слышн\w*|чути|лунають|пролунал\w*|прогремел\w*|гремят|гримить)[^.!\n]{0,60}(взрыв|вибух)|(взрыв|вибух)\w*[^.!\n]{0,60}(слышн|чути|в керчи|в керчі|над мост|над пролив)|сообща\w+ о взрывах|повідомля\w+ про вибухи|explosions? (were |are )?(heard|reported)|подписчик\w*\s+(сообща|пиш)\w+|(сообща\w+|пиш\w+)\s+подписчик|підписник\w*\s+(повідомля|пиш)\w+|(повідомля\w+|пиш\w+)\s+підписник", re.I)
RETRO = re.compile(r"годовщин|річниц|рік тому|год назад|в прошлом году|минулого року|anniversary|years? ago", re.I)


def main() -> None:
    csv.field_size_limit(10 ** 8)
    rows = list(csv.DictReader(open(D / "posts.csv", encoding="utf-8-sig", newline="")))
    uniq = {(r["channel"], r["id"]): r for r in rows}
    rows = sorted(uniq.values(), key=lambda r: r["date_utc"])
    with open(D / "posts_sorted.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    nights = collections.defaultdict(lambda: dict(bridge=collections.defaultdict(list), area=collections.defaultdict(list), closed=set(), live=set()))
    for r in rows:
        if r["channel"] in CHATS:
            continue
        t = r["text"]
        utc = dt.datetime.strptime(r["date_utc"], "%Y-%m-%d %H:%M:%S")
        night = (utc + dt.timedelta(hours=9)).date()
        e = nights[night]
        if CLOSED.search(t):
            e["closed"].add(r["channel"])
        local_h = (utc + dt.timedelta(hours=3)).hour
        if (local_h >= 20 or local_h < 10) and LIVE.search(t) and (AREA.search(t) or BRIDGE.search(t)) and not RETRO.search(t):
            e["live"].add(r["channel"])
        if RETRO.search(t) or not HIT.search(t):
            continue
        if BRIDGE.search(t):
            e["bridge"][r["channel"]].append((utc, r["link"], t))
        elif AREA.search(t):
            e["area"][r["channel"]].append((utc, r["link"], t))

    # ручні позначки (manual_ok, note) з попереднього events.csv зберігаємо при повторному запуску
    old = {}
    if (D / "events.csv").exists():
        old = {r["night"]: r for r in csv.DictReader(open(D / "events.csv", encoding="utf-8-sig", newline=""))}
    out = []
    for night, e in sorted(nights.items()):
        nb, na = len(e["bridge"]), len(set(e["area"]) | set(e["bridge"]))
        level = "A" if nb >= 3 else "B" if nb == 2 else "C" if na >= 2 else ""
        live = len(e["live"])
        # attack = схоже на подію саме цієї ночі: вибухи «наживо» щонайменше з 2 каналів
        attack = "bridge" if live >= 2 and nb >= 2 and e["closed"] else "area" if live >= 2 else ""
        if not level:
            continue
        posts = sorted(p for v in (e["bridge"] if level != "C" else {**e["area"], **e["bridge"]}).values() for p in v)
        first = posts[0]
        out.append(dict(night=night.isoformat(), attack=attack, live_channels=live, level=level, channels_bridge=nb, channels_area=na, bridge_closed=len(e["closed"]),
                        first_post_utc=first[0].strftime("%Y-%m-%d %H:%M"), n_posts=len(posts),
                        channels="; ".join(sorted(e["bridge"] if level != "C" else set(e["area"]) | set(e["bridge"]))),
                        first_link=first[1], sample=re.sub(r"\s+", " ", first[2])[:220], manual_ok=old.get(night.isoformat(), {}).get("manual_ok", ""),
                        note=old.get(night.isoformat(), {}).get("note", "")))
    with open(D / "events.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    c = collections.Counter(x["level"] for x in out)
    print("постів:", len(rows), "| ночей: A", c["A"], " B", c["B"], " C", c["C"], "->", D / "events.csv")
    print("ночей з вибухами наживо:", dict(collections.Counter(x["attack"] or "-" for x in out)))
    for x in out:
        if x["attack"] == "bridge":
            print(x["night"], x["channels_bridge"], "каналів, закриття:", x["bridge_closed"], "|", x["sample"][:110])


if __name__ == "__main__":
    main()
