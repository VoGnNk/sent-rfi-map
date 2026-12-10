from datetime import date
from pathlib import Path

import pytest

from rfi_probe import catalogue, config, download, http


def test_url_must_be_https_and_allowlisted():
    http.check_url("https://catalogue.dataspace.copernicus.eu/odata/v1/Products")
    for bad in (
        "http://catalogue.dataspace.copernicus.eu/x",
        "https://evil.example.com/x",
        "https://catalogue.dataspace.copernicus.eu.evil.com/x",
        "ftp://identity.dataspace.copernicus.eu/x",
    ):
        with pytest.raises(http.UnsafeURL):
            http.check_url(bad)


def test_filename_validation_blocks_traversal():
    assert download.safe_tiff_name("s1a-iw-grd-vv-20240502t035702-001.tiff")
    for bad in ("../x.tiff", "a/b.tiff", "a\\b.tiff", "..tiff", "evil.exe", "x.tiff;rm", "", "x.xml"):
        with pytest.raises(ValueError):
            download.safe_tiff_name(bad)


def test_dest_stays_inside_image_dir(tmp_path: Path):
    dest = download.safe_image_dest(tmp_path, "S1A_TEST.SAFE", "s1a-vv-001.tiff")
    assert tmp_path.resolve() in dest.parents
    with pytest.raises(ValueError):
        download.safe_image_dest(tmp_path, "../escape", "s1a-vv-001.tiff")


def test_filter_rejects_bad_input():
    bbox = catalogue.CRIMEA_BBOX
    with pytest.raises(ValueError):
        catalogue.build_filter(bbox, date(2024, 1, 2), date(2024, 1, 1))
    with pytest.raises(ValueError):
        catalogue.build_filter(bbox, date(2022, 1, 1), date(2024, 1, 1))
    with pytest.raises(ValueError):
        catalogue.build_filter((50, 10, 40, 20), date(2024, 1, 1), date(2024, 2, 1))
    with pytest.raises(ValueError):
        catalogue.build_filter(bbox, date(2024, 1, 1), date(2024, 2, 1), "IW_GRDH') or ('1'='1")


def test_filter_shape():
    flt = catalogue.build_filter(catalogue.CRIMEA_BBOX, date(2024, 1, 1), date(2024, 2, 1))
    assert "SENTINEL-1" in flt and "Intersects" in flt and "2024-01-01T00:00:00.000Z" in flt


def test_product_rejects_bad_id_and_name():
    with pytest.raises(ValueError):
        catalogue.Product("not-a-uuid", "S1A_X.SAFE", "", "")
    with pytest.raises(ValueError):
        catalogue.Product("5656007a-fb45-4f52-a1c4-933653ed2112", "../x", "", "")


def test_env_loader_does_not_override(tmp_path: Path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# c\nFOO_TEST_A="one"\nFOO_TEST_B=two\n', encoding="utf-8")
    monkeypatch.setenv("FOO_TEST_B", "kept")
    monkeypatch.delenv("FOO_TEST_A", raising=False)
    config.load_env_file(env)
    import os
    assert os.environ["FOO_TEST_A"] == "one"
    assert os.environ["FOO_TEST_B"] == "kept"
