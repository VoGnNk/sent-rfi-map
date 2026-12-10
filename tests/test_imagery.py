import numpy as np
import pytest

from rfi_probe import imagery


def _synthetic(rows=3000, cols=3000, bright_row=1500):
    rng = np.random.default_rng(0)
    a = rng.normal(100, 10, (rows, cols)).clip(1, None).astype(np.uint16)
    a[bright_row, 1000:2000] = 2000  # «смуга» на частині дальності
    return a


def test_detects_bright_azimuth_line_in_right_blocks_only():
    arr = _synthetic()
    rm = imagery.detect_rfi(arr, nblocks=6, win=101, z_thr=6.0)
    assert rm.flag[1500].any()
    # блоки 0 і 5 (колонки 0..499 та 2500..2999) смуги не містять
    assert not rm.flag[1500, 0] and not rm.flag[1500, 5]
    assert rm.flag.sum() <= 12  # інших хибних спрацювань майже немає
    m = imagery.scene_metrics(rm)
    assert m["rows_flagged"] >= 1 and m["max_z"] > 6


def test_clean_image_has_no_flags():
    arr = _synthetic(bright_row=0)
    arr[0, :] = 100
    rm = imagery.detect_rfi(arr, nblocks=6)
    assert rm.flag.sum() == 0


def test_detect_bands_finds_wide_additive_band():
    rng = np.random.default_rng(1)
    arr = rng.normal(100, 10, (4000, 3000)).clip(1, None).astype(np.uint16)
    # широка смуга 600 рядків, додана потужність (~+9 дБ), як м'яка завада
    arr[1500:2100] = (arr[1500:2100].astype(np.float64) * 2.8).astype(np.uint16)
    bm = imagery.detect_bands(arr, nblocks=6, group=8, base_win=201)
    mid = bm.excess[1500 // 8 + 5 : 2100 // 8 - 5]
    clean = bm.excess[: 800 // 8]
    assert np.nanmean(mid) > 6
    assert abs(np.nanmean(clean)) < 1.5
    m = imagery.band_scene_metrics(bm)
    assert m["frac3"] > 0.05 and m["max_excess"] > 6


def test_detect_bands_clean_image_is_quiet():
    rng = np.random.default_rng(2)
    arr = rng.normal(100, 10, (4000, 3000)).clip(1, None).astype(np.uint16)
    m = imagery.band_scene_metrics(imagery.detect_bands(arr, nblocks=6))
    assert m["frac6"] == 0.0 and m["mean_excess"] < 1.0


def _linear_geomap(lon0, lat0, rows, cols):
    coef = np.zeros((10, 2))
    coef[0] = (cols / 2, rows / 2)  # константа
    coef[4, 0] = 10000.0            # col від (lon - lon0)
    coef[1, 1] = -10000.0           # row від (lat - lat0), північ угорі
    return imagery.GeoMap(lon0, lat0, coef, (rows, cols), 0.0)


def test_northup_window_and_overlay(tmp_path):
    arr = _synthetic()
    gm = _linear_geomap(36.5, 45.3, 3000, 3000)
    win = imagery.northup_window(arr, gm, 45.3, 36.5, half_km=1.0, px_m=50.0)
    assert win is not None and win.db.shape == (40, 40)
    assert np.isfinite(win.db).all()
    imagery.window_png(win, tmp_path / "w.png")
    rm = imagery.detect_rfi(arr, nblocks=6)
    imagery.overlay_png(rm, win, tmp_path / "o.png")
    assert (tmp_path / "w.png").stat().st_size > 0 and (tmp_path / "o.png").stat().st_size > 0
    wm = imagery.window_metrics(rm, win)
    assert wm["win_cells_valid"] > 0


def test_window_outside_scene_returns_none():
    arr = _synthetic()
    gm = _linear_geomap(36.5, 45.3, 3000, 3000)
    assert imagery.northup_window(arr, gm, 50.0, 40.0, half_km=1.0) is None


def test_geomap_fit_recovers_linear_mapping():
    # Побудуємо GCP-сітку вручну й перевіримо апроксимацію поліномом.
    lon, lat = np.meshgrid(np.linspace(35, 37, 10), np.linspace(44.5, 46.0, 8))
    lon, lat = lon.ravel(), lat.ravel()
    col, row = (lon - 35) * 1000, (46 - lat) * 1000
    lon0, lat0 = lon.mean(), lat.mean()
    a = imagery._terms(lon - lon0, lat - lat0)
    coef, *_ = np.linalg.lstsq(a, np.stack([col, row], axis=1), rcond=None)
    gm = imagery.GeoMap(lon0, lat0, coef, (1500, 2000), 0.0)
    c, r = gm.to_pixel(36.0, 45.0)
    assert c == pytest.approx(1000, abs=0.01) and r == pytest.approx(1000, abs=0.01)
