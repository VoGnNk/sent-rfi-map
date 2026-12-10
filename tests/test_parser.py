import pytest

from rfi_probe import rfi_parser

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
