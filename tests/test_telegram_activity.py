import asyncio, csv, datetime as dt, json, sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analysis"))
import telegram_activity as ta
from rfi_probe.tgwords import classify, keep

UTC = dt.timezone.utc
SINCE = dt.datetime(2025, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("text,place,topic", [
    ("Вночі дрони атакували порт Новоросійська", "novorossiysk", "drone"),
    ("Уничтожены 34 БПЛА над акваторией Черного моря", "black_sea", "drone"),
    ("В Крыму поражена РЛС «Небо-М»", "crimea", "radar"),
    ("Ukrainian drones struck the refinery in Tuapse", "tuapse", "strike"),
    ("У Саках працює ППО", "saky", "airdefence"),
    ("СБУ уразила С-400 біля Севастополя", "sevastopol", "ops"),
])
def test_kept(text, place, topic):
    p, t = classify(text)
    assert place in p and topic in t and keep(p, t)


@pytest.mark.parametrize("text", ["Жители Краснодара отметили день города", "Збитки фермерів у Маріуполі зростають", "Погода в Севастополі: сонячно",
                                  "Тормоза и гвардейская бригада", "Удар по Харкову", "Ребята, всем привет"])
def test_dropped(text):
    assert not keep(*classify(text))


class Client:
    """Канал із n постів, який може обірватися після stop постів."""
    def __init__(self, n, stop=None):
        self.n, self.stop = n, stop

    async def iter_messages(self, ch, reverse, min_id=0, offset_date=None):
        assert reverse
        for k, i in enumerate(range(min_id + 1, self.n + 1)):
            if self.stop is not None and k == self.stop:
                raise ConnectionError
            yield NS(id=i, date=SINCE + dt.timedelta(hours=i), message="Взрыв в Керчи" if i % 2 else "Погода", views=1, forwards=None)


def test_resume_has_no_gaps_or_duplicates(tmp_path):
    state, total = {}, {}
    with pytest.raises(ConnectionError):
        asyncio.run(ta.collect(Client(1700, stop=1234), "x", SINCE, tmp_path, state, total))
    state, total = (json.loads((tmp_path / f"activity_{n}.json").read_text(encoding="utf-8")) for n in ("state", "total"))
    assert state["x"] == 1000
    asyncio.run(ta.collect(Client(1700), "x", SINCE, tmp_path, state, total))
    ids = [int(r["id"]) for r in csv.DictReader(open(tmp_path / "activity.csv", encoding="utf-8-sig"))]
    assert ids == list(range(1, 1701, 2)) and sum(total["x"].values()) == 1700
