"""Таблиця атак за дописами Telegram: доба × місце, скільки незалежних сторін підтверджує, яка зброя.

Доба рахується від 18:00 попереднього дня до 18:00 за Києвом, щоб ніч не ділилася навпіл.
Подія зараховується, лише якщо місце і слово про вибух, удар чи збиття стоять в одному реченні.
    .venv\\Scripts\\python.exe -X utf8 analysis\\telegram_attacks.py
Вихід: data/telegram/attacks.csv, data/telegram/attack_posts.csv (речення-докази), monthly.json, data/telegram/mod_russia.csv
"""
from __future__ import annotations
import collections, csv, datetime as dt, json, re, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rfi_probe.tgwords import P_RE, T_RE  # noqa: E402
TG = ROOT / "data/telegram"
KYIV = ZoneInfo("Europe/Kyiv")

RU_OFFICIAL = "mod_russia razvozhaev opershtab23 kondratyevvi Aksenov82 yuri_slusar gubernator_46 busargin_r mos_sobyanin avbogomaz most_official tass_agency KrymskiiMost".split()
RU_OTHER = ("bazabazon shot_shot chp_sevastopol crimea24new mash_na_volne chp_krasnodar chp_sochi rostov_glavniy donday mash_gor mash_donbass donetsk_chp riamelitopol melitopol_ru "
            "belgorod01 gorod_kursk moscowmap boris_rozhin dva_majors milinfolive infantmilitario zvizdecmanhustu rybar_in_english ChDambiev dosye_shpiona readovkanews mash "
            "ostorozhno_novosti chp_crimea tipichyi_dzhankoi jankoy ne_rybar").split()
INDEPENDENT = "astrapress agentstvonews theinsider sotaproject bbcrussian meduzalive sitreports osintdefender KyivIndependent_official krymrealii radiosvoboda qirimnews".split()
SIDE = {c.lower(): s for s, L in (("ru_off", RU_OFFICIAL), ("ru", RU_OTHER), ("ind", INDEPENDENT)) for c in L}   # решта каналів українські

HIT = re.compile(r"вибух\w*|взрыв\w*|explosion\w*|прил[іье]?[оіёе]т\w*|(?:за|ви)?гор[іи]\w*|пожеж\w*|пожар\w*|возгоран\w*|ура(?:ж|з)\w+|пора(?:жен|зил)\w*|влучан\w+|влучи\w+|попадан\w+|\bstruck\b|\bhit\b|обломк\w+|уламк\w+", re.I)
ATT = re.compile(r"\bатак\w+|\battack\w*|\bудар(?!ени|ник|ниц)\w*|\bstrikes?\b|збит(?!к)\w+|сбит\w+|сбил\w*|збил\w*|уничтож\w+|перехва[тч]\w+|перехоплен\w+|отраж\w+|працю\w+ ппо|работа\w+ пво", re.I)
# пуски з цих місць по Україні, прогнози, річниці, навчання та планові роботи не є атакою на місце
NOT = re.compile(r"\bпуск\w*|запуск\w*|з (?:напрямк\w+|район\w+)|із напрямк\w+|з аеродром\w+|с аэродром\w+|launched from|напрямк[иу]:|річниц\w+|годовщин\w+|навчан\w+|учени[яй]\w*|планов\w+ (?:работ|взрыв)|обезвре\w+|разминир\w+|розмін\w+|дтп|бытов\w+|газов\w+ баллон"
                 r"|\bсуд\w{0,3}\b|приговор\w*|вирок\w*|засуд\w+|осужд[её]н\w*|завербов\w+|обвин\w+|\bсву\b|взрывчатк\w+|вибухівк\w+|самодельн\w+|тайник\w*"   # кримінальні справи
                 r"|футболк\w*|\bдонат\w*|розіграш\w*|розыгрыш\w*"
                 r"|\b20(?:1\d|2[0-4])\b|за (?:дв[еі]|три|чотири|четыре|последн\w+|останн\w+) (?:недел\w+|тижн\w+|месяц\w*|місяц\w*)|в прошлом|минулого|раніше|ранее|нагадаємо|напомним|накануне|с начала (?:года|войны)|з початку (?:року|війни)"   # згадки минулого
                 r"|\bвсу\b|\bafu\b|жив\w+ сил\w+|живої сили|направлени\w+|на \w+ напрямку|теробороны|группировк\w+ войск|жил\w+ дом\w* в алчевск\w+", re.I)
SENT = re.compile(r"(?<=[.!?…])\s+|\n+")
MISS, DRONE, SEA = T_RE["missile"], T_RE["drone"], re.compile(r"\bбек\w{0,2}\b|безэкипаж\w+|безек[іи]паж\w+|sea baby|magura|магур\w+|морськ\w+ дрон\w*", re.I)
MOD = re.compile(r"(?:уничтожен\w*|перехвачен\w*|сбит\w*)[^.]{0,80}?(\d+)\s+(?:украинск\w+\s+)?(?:беспилотн\w+|бпла)", re.I)


def day_of(utc: str) -> str:
    t = dt.datetime.fromisoformat(utc[:19]).replace(tzinfo=dt.timezone.utc).astimezone(KYIV)
    return f"{t + dt.timedelta(hours=6):%Y-%m-%d}"


def events(text: str, places: list[str]) -> dict[str, tuple[bool, set]]:
    """{місце: (чи є влучання, зброя)} з речень, де місце і подія стоять разом. Зброю шукаємо в усьому дописі."""
    out: dict[str, tuple[bool, set]] = {}
    for s in SENT.split(text):
        hit, att = HIT.search(s), ATT.search(s)
        if not (hit or att) or NOT.search(s):
            continue
        for p in places:
            if P_RE[p].search(s):
                out[p] = (bool(hit) or out.get(p, (False,))[0], set())
    if out:
        w = {n for n, r in (("missile", MISS), ("drone", DRONE), ("sea", SEA)) if r.search(text)}
        out = {p: (h, w) for p, (h, _) in out.items()}
    return out


def level(sides: dict[str, set]) -> str:
    """Незалежність джерел: both = про це пишуть і українські/незалежні, і російські канали."""
    ua, ru = len(sides["ua"]) + len(sides["ind"]), len(sides["ru"]) + len(sides["ru_off"])
    return "both" if ua and ru else "ua_only" if ua else "ru_only"


def parse(rows: list[tuple]) -> list[tuple]:
    """[(доба, місце, канал, влучання, зброя, перегляди, посилання, речення)] для пачки дописів."""
    out = []
    for ch, utc, places, views, link, text in rows:
        for p, (hit, w) in events(text, places.split(";")).items():
            sent = next(s for s in SENT.split(text) if P_RE[p].search(s) and (HIT.search(s) if hit else ATT.search(s)) and not NOT.search(s))
            out.append((day_of(utc), p, ch, int(hit), "+".join(sorted(w)), int(float(views or 0)), link, " ".join(sent.split())[:300]))
    return out


def main() -> None:
    csv.field_size_limit(10 ** 9); jobs = []
    A = collections.defaultdict(lambda: {"ch": {k: set() for k in ("ua", "ind", "ru", "ru_off")}, "hit": set(), "w": collections.Counter(), "link": []})
    M = collections.defaultdict(collections.Counter); mod = collections.defaultdict(int); seen = set()
    for r in csv.DictReader(open(TG / "activity.csv", encoding="utf-8-sig")):
        if r["link"] in seen or r["date_utc"] < "2025-01-01": continue
        seen.add(r["link"]); ch, text, mon = r["channel"], r["text"], r["date_utc"][:7]
        topics = set(r["topics"].split(";")); places = [p for p in r["places"].split(";") if p]
        for t in topics: M[t][mon, ch] += 1
        if ch == "mod_russia":
            for s in SENT.split(text):
                m = MOD.search(s)
                if m and int(m[1]) < 1500 and re.search(r"ноч|мск", s): mod[day_of(r["date_utc"])] = max(mod[day_of(r["date_utc"])], int(m[1]))
        if ch == "kpszsu" or not places or not topics & {"strike", "airdefence", "drone", "missile"}: continue
        jobs.append((ch, r["date_utc"], r["places"], r["views"], r["link"], text))
    with ProcessPoolExecutor(3) as pool:
        E = [e for part in pool.map(parse, [jobs[i:i + 4000] for i in range(0, len(jobs), 4000)]) for e in part]
    with open(TG / "attack_posts.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow("date place channel side hit weapon views link sentence".split())
        for d, p, ch, hit, wp, views, link, sent in E:
            side = SIDE.get(ch.lower(), "ua"); w.writerow([d, p, ch, side, hit, wp, views, link, sent])
            x = A[d, p]; x["ch"][side].add(ch); x["w"].update(filter(None, wp.split("+"))); x["link"].append((views, bool(hit), link))
            if hit: x["hit"].add(ch)
    with open(TG / "attacks.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow("date place level channels ua ind ru ru_off hit_channels drone missile sea link".split())
        for (d, p), a in sorted(A.items()):
            c = a["ch"]; best = max(a["link"], key=lambda x: (x[1], x[0]))[2]
            w.writerow([d, p, level(c), sum(map(len, c.values())), *(len(c[k]) for k in ("ua", "ind", "ru", "ru_off")), len(a["hit"]), a["w"]["drone"], a["w"]["missile"], a["w"]["sea"], best])
    total = json.loads((TG / "activity_total.json").read_text(encoding="utf-8"))
    months = sorted({m for v in total.values() for m in v if "2025-01" <= m <= "2026-12"})
    # рівна вага каналів: частка теми в кожному каналі, що працював весь час, потім середнє
    steady = [c for c, v in total.items() if all(v.get(m, 0) >= 20 for m in months)]
    share = {t: {m: sum(M[t][m, c] / total[c][m] for c in steady) / len(steady) for m in months} for t in T_RE}
    (TG / "monthly.json").write_text(json.dumps({"steady_channels": steady, "share": share}, ensure_ascii=False, indent=0), encoding="utf-8")
    with open(TG / "mod_russia.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["date", "drones_claimed"]); w.writerows(sorted(mod.items()))
    print(f"дописів {len(seen)}, пар доба-місце {len(A)}, постійних каналів {len(steady)}, діб у міноборони РФ {len(mod)}")


if __name__ == "__main__":
    main()
