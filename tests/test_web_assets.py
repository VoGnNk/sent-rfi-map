"""Картинки й карта сайту: прозорі краї, лінії рівня, проєкція, і чи всі файли, на які посилається сайт, є на диску."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import upload_hf  # noqa: E402
from basemap import merc, span, unmerc  # noqa: E402
from glow import contours, field  # noqa: E402
from web_images import mask  # noqa: E402


def test_mask_hides_slanted_empty_edge():
    a = np.full((200, 200), 9)
    for y in range(200): a[y, :60 - y // 5] = 0
    m = mask(a)
    assert (m == (a > 0)).all()


def test_mask_keeps_dark_water_at_the_edge():
    a = np.full((200, 200), 9); a[20:30, :50] = 0; a[60:160:2, :40] = 0; a[100:150, 80:120] = 0; a[160:195, :8] = 0   # рвані темні рядки й темна пляма всередині
    assert mask(a).all()


def test_mask_of_empty_row():
    assert not mask(np.zeros((2, 40), int)).any()


def test_contour_of_a_hill_is_a_closed_ring():
    y, x = np.mgrid[-20:21, -20:21]; lines = contours(-np.hypot(x, y).astype(float), -10.3)
    assert len(lines) == 1 and np.allclose(lines[0][0], lines[0][-1])
    assert np.allclose(np.hypot(*(lines[0] - 20).T), 10.3, atol=.1)


def test_field_keeps_a_constant_level():
    cells = [[44 + i * .1, 34 + j * .1, .2, 9] for i in range(20) for j in range(20)]
    v, w = field({"cells": cells, "dlat": .1, "dlon": .1}, np.array([45.0]), np.array([35.0]))
    assert v[0, 0] == pytest.approx(.2) and w[0, 0] > 1


def test_mercator_round_trip():
    assert unmerc(*merc(36.5, 45.3)) == pytest.approx((36.5, 45.3))


def test_source_png_stays_home():
    s = upload_hf.SRC
    assert not upload_hf.wanted(s / "images/saky/a.png") and upload_hf.wanted(s / "images/saky/a.webp")
    assert upload_hf.wanted(s / "signals/saky/a.png")


def test_every_map_sheet_exists():
    m = json.loads((ROOT / "web/src/mapdata.json").read_text(encoding="utf-8")); d = ROOT / "web/public/map"
    assert all((d / f"{n}_heat.webp").exists() for n in m["sheets"]) and {p["id"] for p in m["points"]} <= set(m["near"])


def test_every_map_tile_exists():
    """Сайт просить усі квадрати в межах карти: жодного пропуску бути не може."""
    m = json.loads((ROOT / "web/src/mapdata.json").read_text(encoding="utf-8")); d = ROOT / "web/public/map"; (s, w), (n, e) = m["sheets"]["overview"]
    for folder, top in (("t", 9), ("h", 8)):
        for z in range(5, top + 1):
            assert all((d / folder / str(z) / f"{x}_{y}.webp").exists() for q in [span((w, s, e, n), z)] for x in range(q[0], q[2] + 1) for y in range(q[1], q[3] + 1))
    for (s, w), (n, e) in m["deep"]:
        q = span((w, s, e, n), 10)
        assert all((d / "t/10" / f"{x}_{y}.webp").exists() for x in range(q[0], q[2] + 1) for y in range(q[1], q[3] + 1))
    for p in m["points"]:   # навколо кожного місця карта докладна
        assert any(s < p["lat"] - .2 and p["lat"] + .2 < n and w < p["lon"] - .3 and p["lon"] + .3 < e for (s, w), (n, e) in m["deep"])


def test_story_numbers_agree():
    s = json.loads((ROOT / "web/src/story.json").read_text(encoding="utf-8"))
    assert s["images"] == sum(p["n"] for p in s["places"]) and len(s["bridge"]) == next(p["n"] for p in s["places"] if p["id"] == "kerch_bridge")
    assert len(s["pairs"]["dots"]) == s["pairs"]["n"] and all(len(y) == 12 for y in s["attacks"])
    assert all((ROOT / "web/public/story" / f"{x['k']}.webp").exists() for x in s["signals"])
