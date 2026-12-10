import json
from pathlib import Path

import pytest

from rfi_probe import export, geo, locations

FOOTPRINT = "geography'SRID=4326;POLYGON ((34.5 45.0, 35.0 46.5, 31.6 46.9, 31.3 45.4, 34.5 45.0))'"


def test_parse_ring_and_point_in_ring():
    ring = geo.parse_ring(FOOTPRINT)
    assert len(ring) == 5
    assert geo.point_in_ring(33.5, 45.8, ring) is True
    assert geo.point_in_ring(40.0, 45.8, ring) is False
    assert geo.parse_ring("сміття") == []
    assert geo.parse_ring("") == []


def test_locations_file_is_valid():
    locs = locations.load_locations()
    assert len({l.id for l in locs}) == len(locs)
    assert all(l.kind in locations.KINDS for l in locs)


def _make_scene(root: Path, name: str, start: str, with_tiff=True, size_bytes=None):
    d = root / name
    d.mkdir()
    if with_tiff:
        (d / "s1-vv.tiff").write_bytes(b"x" * 2048)
    (d / "product.json").write_text(
        json.dumps({"id": "x", "name": name, "start": start, "footprint": FOOTPRINT,
                    **({"size_bytes": size_bytes} if size_bytes else {})}), encoding="utf-8"
    )


def test_build_scenes(tmp_path: Path):
    _make_scene(tmp_path, "S1C_TEST_A.SAFE", "2026-11-08T03:47:54Z")
    _make_scene(tmp_path, "S1A_TEST_B.SAFE", "2025-11-08T15:28:08Z")
    _make_scene(tmp_path, "S1D_NO_TIFF.SAFE", "2026-01-01T00:00:00Z", with_tiff=False)  # без розміру: пропуск
    _make_scene(tmp_path, "S1D_DELETED.SAFE", "2026-02-01T00:00:00Z", with_tiff=False, size_bytes=5 * 1024**3)
    pts = [
        locations.Location("inside", "In", 45.8, 33.5, "target"),
        locations.Location("outside", "Out", 10.0, 10.0, "control"),
    ]
    ds = export.build_scenes(tmp_path, pts)
    assert [s["sat"] for s in ds["scenes"]] == ["S1A", "S1D", "S1C"]  # за датою; без розміру пропущено
    deleted = ds["scenes"][1]
    assert deleted["on_disk"] is False and deleted["size_gb"] == 5.0  # tiff видалено після аналізу, запис лишився
    assert ds["scenes"][0]["pass"] == "PM" and ds["scenes"][1]["pass"] == "AM"
    assert all(s["points"] == ["inside"] for s in ds["scenes"])
    assert ds["scenes"][0]["ring"][0] == [45.0, 34.5]  # [lat, lon]
    assert [p["id"] for p in ds["points"]] == ["inside", "outside"]


def test_build_scenes_missing_dir(tmp_path: Path):
    assert export.build_scenes(tmp_path / "нема", [])["scenes"] == []


def test_export_refuses_path_outside_project(tmp_path: Path):
    with pytest.raises(ValueError):
        export.write_dataset({"a": 1}, tmp_path / "x.json", tmp_path / "other")
