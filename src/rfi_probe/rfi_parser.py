"""Розбір RFI-анотації Sentinel-1 L1 (схема перевірена на реальному файлі IW GRDH, травень 2024).

Структура файлу:
  /rfi/adsHeader/{polarisation, startTime, stopTime, ...}
  /rfi/rfiMitigationApplied
  /rfi/rfiDetectionFromNoiseReportList/rfiDetectionFromNoiseReport[]
        {swath, noiseSensingTime, rfiDetected, maxKLDivergence, maxFisherZ, maxRfiPsd}
  /rfi/rfiBurstReportList/rfiBurstReport[]
        {swath, azimuthTime, inBandOutBandPowerRatio}

НЕ ВІДОМО (не знайшов у документації): порогові значення та одиниці для KL / FisherZ /
inBandOutBandPowerRatio. Тому метрики порівнюються ВІДНОСНО (Крим проти контролю, час проти часу),
а не як абсолютне «є/немає завад».

XML завжди парситься через defusedxml (XXE, billion laughs).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from defusedxml import ElementTree as SafeET


@dataclass
class RfiReport:
    polarisation: str
    mitigation: str
    n_noise: int
    n_detected: int
    max_kl: float | None
    max_fisher_z: float | None
    max_psd: float | None
    n_burst: int
    ratio_median: float | None
    ratio_max: float | None

    @property
    def det_fraction(self) -> float | None:
        return self.n_detected / self.n_noise if self.n_noise else None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["det_fraction"] = self.det_fraction
        return d


def _num(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        v = float(text.strip())
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _max(values: list[float]) -> float | None:
    return max(values) if values else None


def parse_rfi_bytes(data: bytes) -> RfiReport:
    root = SafeET.fromstring(data, forbid_dtd=True)
    noise = list(root.iter("rfiDetectionFromNoiseReport"))
    bursts = list(root.iter("rfiBurstReport"))
    kl = [v for n in noise if (v := _num(n.findtext("maxKLDivergence"))) is not None]
    fz = [v for n in noise if (v := _num(n.findtext("maxFisherZ"))) is not None]
    psd = [v for n in noise if (v := _num(n.findtext("maxRfiPsd"))) is not None]
    ratios = [v for b in bursts if (v := _num(b.findtext("inBandOutBandPowerRatio"))) is not None]
    return RfiReport(
        polarisation=(root.findtext("adsHeader/polarisation") or "").strip().upper()[:4],
        mitigation=(root.findtext("rfiMitigationApplied") or "").strip()[:40],
        n_noise=len(noise),
        n_detected=sum(1 for n in noise if (n.findtext("rfiDetected") or "").strip().lower() == "true"),
        max_kl=_max(kl),
        max_fisher_z=_max(fz),
        max_psd=_max(psd),
        n_burst=len(bursts),
        ratio_median=median(ratios) if ratios else None,
        ratio_max=_max(ratios),
    )


def parse_rfi_file(path: Path) -> RfiReport:
    return parse_rfi_bytes(path.read_bytes())


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def tag_paths(data: bytes, max_paths: int = 500) -> list[tuple[str, int, str]]:
    """Для команди inspect: (шлях тегів, кількість, приклад значення)."""
    root = SafeET.fromstring(data, forbid_dtd=True)
    seen: dict[str, list] = {}

    def walk(el, prefix: str) -> None:
        path = f"{prefix}/{_local(el.tag)}"
        entry = seen.setdefault(path, [0, ""])
        entry[0] += 1
        if len(el) == 0 and not entry[1] and el.text and el.text.strip():
            entry[1] = el.text.strip()[:60]
        for child in el:
            walk(child, path)

    walk(root, "")
    return [(p, c, s) for p, (c, s) in list(seen.items())[:max_paths]]
