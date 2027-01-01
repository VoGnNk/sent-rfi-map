import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analysis"))
from telegram_attacks import day_of, events, level  # noqa: E402


def test_day_starts_at_18_kyiv():
    assert day_of("2026-06-20 14:59:00") == "2026-06-20"   # 17:59 літнього часу
    assert day_of("2026-06-20 15:00:00") == "2026-06-21"
    assert day_of("2026-12-20 16:00:00") == "2026-12-21"   # зимовий час


def test_hit_needs_place_in_same_sentence():
    assert events("Вибухи в Туапсе, горить НПЗ після атаки дронів.", ["tuapse"]) == {"tuapse": (True, {"drone"})}
    assert events("Гарна погода в Туапсе. Вибухи в Одесі.", ["tuapse"]) == {}


def test_not_events():
    for t in ("Пуски шахедів з Приморсько-Ахтарська, вибухи можливі.", "Суд дал 12 лет за взрыв в Севастополе.", "Нагадаємо, вибухи в Севастополі були торік."):
        assert events(t, ["primorsko_akhtarsk", "sevastopol"]) == {}, t


def test_level():
    s = dict(ua=set(), ind=set(), ru=set(), ru_off=set())
    assert level(s | {"ru": {"a"}}) == "ru_only"
    assert level(s | {"ind": {"a"}}) == "ua_only"
    assert level(s | {"ind": {"a"}, "ru_off": {"b"}}) == "both"
