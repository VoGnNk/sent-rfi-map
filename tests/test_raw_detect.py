import numpy as np

from rfi_probe import raw_detect as D


def _scene(add_rows=None, db_change=0.0, sea_change=0.0):
    rng = np.random.default_rng(1)
    row = np.repeat(np.arange(1, 301)[:, None], 300, 1)
    ref = np.where(np.arange(300)[None] < 150, 20.0, 35.0) * np.ones((300, 1))
    db = ref + rng.normal(0, 1, ref.shape); raw = np.zeros(ref.shape)
    db[:, :150] += sea_change
    if add_rows:
        db[slice(*add_rows)] += db_change; raw[slice(*add_rows)] = 10
    return db, ref, raw, row, np.zeros(ref.shape, int)


def test_stretch_maps_burst_to_image_time():
    t = np.arange(0, 1, 0.001); e = np.where(np.abs(t - 0.6) < 0.02, 10.0, 0.0)
    tz = np.arange(-1.5, 2.5, 0.01); v = D.raw_on_time(tz, t, e, "iw2")
    peak = tz[np.nanargmax(v)]
    assert abs(peak - (t.mean() + (0.6 - t.mean()) * D.STRETCH["iw2"])) < 0.1
    assert np.isnan(v[0])   # поза блоком


def test_bright_band_is_red_and_dark_band_negative():
    L = D.detect(*_scene((100, 140), 10.0)); assert np.median(L[110:130]) > 5 and abs(np.median(L[:80])) < 0.5
    L = D.detect(*_scene((100, 140), -10.0)); assert np.median(L[110:130]) < -5


def test_rough_sea_without_raw_is_ignored():
    L = D.detect(*_scene(sea_change=8.0)); assert np.abs(L).max() == 0


def test_calm_sea_is_not_a_hole():
    db, ref, raw, row, sw = _scene(sea_change=-6.0); raw[100:140] = 5
    assert (D.detect(db, ref, raw, row, sw) < 0).sum() == 0
