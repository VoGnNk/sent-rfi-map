import json
from datetime import timezone  # noqa: F401
from pathlib import Path

import pytest

from rfi_probe import export, geo, locations, rfi_parser
from rfi_probe.report import footprint_bounds

# СИНТЕТИЧНИЙ файл за структурою реального RFI-XML (значення вигадані для тесту).
SAMPLE = b"""<?xml version="1.0"?>
<rfi>
  <adsHeader><polarisation>VV</polarisation></adsHeader>
  <rfiMitigationApplied>None</rfiMitigationApplied>
  <rfiDetectionFromNoiseReportList count="3">
    <rfiDetectionFromNoiseReport><swath>IW1</swath><rfiDetected>false</rfiDetected>
      <maxKLDivergence>2.0</maxKLDivergence><maxFisherZ>3.0</maxFisherZ><maxRfiPsd>0.0</maxRfiPsd></rfiDetectionFromNoiseReport>
    <rfiDetectionFromNoiseReport><swath>IW1</swath><rfiDetected>true</rfiDetected>
      <maxKLDivergence>50.0</maxKLDivergence><maxFisherZ>9.0</maxFisherZ><maxRfiPsd>1.5</maxRfiPsd></rfiDetectionFromNoiseReport>
    <rfiDetectionFromNoiseReport><swath>IW2</swath><rfiDetected>false</rfiDetected>
      <maxKLDivergence>1.0</maxKLDivergence><maxFisherZ>1.0</maxFisherZ><maxRfiPsd>0.0</maxRfiPsd></rfiDetectionFromNoiseReport>
  </rfiDetectionFromNoiseReportList>
  <rfiBurstReportList count="3">
    <rfiBurstReport><swath>IW1</swath><inBandOutBandPowerRatio>2.0</inBandOutBandPowerRatio></rfiBurstReport>
    <rfiBurstReport><swath>IW1</swath><inBandOutBandPowerRatio>4.0</inBandOutBandPowerRatio></rfiBurstReport>
    <rfiBurstReport><swath>IW2</swath><inBandOutBandPowerRatio>10.0</inBandOutBandPowerRatio></rfiBurstReport>
  </rfiBurstReportList>
</rfi>"""

FOOTPRINT = "geography'SRID=4326;POLYGON ((34.5 45.0, 35.0 46.5, 31.6 46.9, 31.3 45.4, 34.5 45.0))'"


def test_parse_real_schema():
    r = rfi_parser.parse_rfi_bytes(SAMPLE)
    assert r.polarisation == "VV" and r.mitigation == "None"
    assert (r.n_noise, r.n_detected) == (3, 1)
    assert r.det_fraction == pytest.approx(1 / 3)
    assert r.max_kl == 50.0 and r.max_fisher_z == 9.0 and r.max_psd == 1.5
    assert r.n_burst == 3 and r.ratio_median == 4.0 and r.ratio_max == 10.0


def test_empty_file_gives_none_not_crash():
    r = rfi_parser.parse_rfi_bytes(b"<rfi/>")
    assert r.n_noise == 0 and r.det_fraction is None and r.ratio_median is None


def test_xxe_and_dtd_are_rejected():
    evil = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>'
    with pytest.raises(Exception):
        rfi_parser.parse_rfi_bytes(evil)


def test_billion_laughs_rejected():
    evil = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><l>&b;</l>'
    with pytest.raises(Exception):
        rfi_parser.parse_rfi_bytes(evil)


def test_tag_paths():
    paths = rfi_parser.tag_paths(SAMPLE)
    assert any(p.endswith("/rfiBurstReport/inBandOutBandPowerRatio") and c == 3 for p, c, _ in paths)


def test_footprint_bounds_and_ring():
    assert footprint_bounds(FOOTPRINT) == (31.3, 45.0, 35.0, 46.9)
    assert footprint_bounds("") is None
    ring = geo.parse_ring(FOOTPRINT)
    assert len(ring) == 5
    assert geo.point_in_ring(33.5, 45.8, ring) is True
    assert geo.point_in_ring(40.0, 45.8, ring) is False
    assert geo.parse_ring("мусор") == []


def test_locations_file_is_valid():
    locs = locations.load_locations()
    assert {l.kind for l in locs} == {"target", "control"}
    assert len({l.id for l in locs}) == len(locs)


def test_build_dataset(tmp_path: Path):
    prod = tmp_path / "S1A_TEST.SAFE"
    prod.mkdir()
    (prod / "rfi-vv.xml").write_bytes(SAMPLE)
    (prod / "product.json").write_text(
        json.dumps({"id": "x", "name": "S1A_TEST.SAFE", "start": "2024-05-02T03:57:02Z", "footprint": FOOTPRINT}),
        encoding="utf-8",
    )
    locs = [
        locations.Location("inside", "In", 45.8, 33.5, "target"),
        locations.Location("outside", "Out", 10.0, 10.0, "control"),
    ]
    ds = export.build_dataset(tmp_path, locs)
    assert len(ds["scenes"]) == 1
    sc = ds["scenes"][0]
    assert sc["locations"] == ["inside"] and "VV" in sc["pol"] and len(sc["ring"]) == 5
    assert sc["ring"][0] == [45.0, 34.5]  # [lat, lon]


def test_export_refuses_path_outside_project(tmp_path: Path):
    with pytest.raises(ValueError):
        export.write_dataset({"a": 1}, tmp_path / "x.json", tmp_path / "other")
