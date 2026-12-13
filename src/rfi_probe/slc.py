"""Читання SLC Sentinel-1 IW: анотація підсмуги (час, частоти, бурсти) і комплексні дані tiff.

SLC-tiff це CInt16 (пари int16 re/im). tifffile такий формат може не прочитати, тому є запасний
читач: рядки беруться напряму з несжатих смуг файлу.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import tifffile
from defusedxml import ElementTree as ET


@dataclass
class SwathInfo:
    swath: str
    radar_freq: float          # Гц, центральна частота (≈5.405 ГГц)
    fs: float                  # Гц, частота дискретизації по дальності
    slant_t0: float            # с, час до першого відліку
    az_dt: float               # с, крок за азимутом (між рядками SLC)
    n_lines: int
    n_samples: int
    lines_per_burst: int
    samples_per_burst: int
    prf: float
    tx_pulse_len: float        # с
    tx_ramp_rate: float        # Гц/с
    proc_bw_range: float       # Гц
    bursts: list[dict] = field(default_factory=list)  # {"time": str, "first": ndarray, "last": ndarray}


def _f(node, path: str, default=None):
    el = node.find(path)
    return default if el is None or el.text is None else el.text.strip()


def load_annotation(path: Path) -> SwathInfo:
    root = ET.parse(str(path)).getroot()
    swath = _f(root, "adsHeader/swath", "")
    sw = root.find("swathTiming")
    bursts = []
    for b in sw.findall("burstList/burst"):
        first = np.array([float(x) for x in b.find("firstValidSample").text.split()])
        last = np.array([float(x) for x in b.find("lastValidSample").text.split()])
        bursts.append({"time": _f(b, "azimuthTime"), "first": first, "last": last})
    dl = root.find("generalAnnotation/downlinkInformationList/downlinkInformation")
    pr = root.find("imageAnnotation/processingInformation/swathProcParamsList/swathProcParams/rangeProcessing")
    return SwathInfo(
        swath=swath,
        radar_freq=float(_f(root, "generalAnnotation/productInformation/radarFrequency")),
        fs=float(_f(root, "generalAnnotation/productInformation/rangeSamplingRate")),
        slant_t0=float(_f(root, "imageAnnotation/imageInformation/slantRangeTime")),
        az_dt=float(_f(root, "imageAnnotation/imageInformation/azimuthTimeInterval")),
        n_lines=int(_f(root, "imageAnnotation/imageInformation/numberOfLines")),
        n_samples=int(_f(root, "imageAnnotation/imageInformation/numberOfSamples")),
        lines_per_burst=int(_f(sw, "linesPerBurst")),
        samples_per_burst=int(_f(sw, "samplesPerBurst")),
        prf=float(_f(dl, "prf", "nan")) if dl is not None else float("nan"),
        tx_pulse_len=float(_f(dl, "txPulseLength", "nan")) if dl is not None else float("nan"),
        tx_ramp_rate=float(_f(dl, "txPulseRampRate", "nan")) if dl is not None else float("nan"),
        proc_bw_range=float(_f(pr, "processingBandwidth", "nan")) if pr is not None else float("nan"),
        bursts=bursts,
    )


class SlcTiff:
    """Доступ до рядків комплексного SLC-tiff (CInt16) без завантаження всього файлу."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._tf = tifffile.TiffFile(str(self.path))
        page = self._tf.pages[0]
        self.page = page
        self.n_lines = page.imagelength
        self.n_samples = page.imagewidth
        self.rows_per_strip = page.rowsperstrip
        self.compression = int(page.compression)
        self.offsets = page.dataoffsets
        self.counts = page.databytecounts
        self.samplesperpixel = page.samplesperpixel
        self.bits = page.bitspersample
        self._fh = open(self.path, "rb")

    def close(self) -> None:
        self._fh.close()
        self._tf.close()

    def read_lines(self, y0: int, y1: int) -> np.ndarray:
        """Комплексний масив complex64 форми (y1-y0, n_samples). Лише несжатий файл зі смугами."""
        if self.compression != 1:
            raise RuntimeError(f"Стиснення {self.compression} не підтримується")
        rps = self.rows_per_strip
        out = np.empty((y1 - y0, self.n_samples), dtype=np.complex64)
        for s in range(y0 // rps, (y1 - 1) // rps + 1):
            sy0, sy1 = s * rps, min((s + 1) * rps, self.n_lines)
            self._fh.seek(self.offsets[s])
            raw = np.frombuffer(self._fh.read(self.counts[s]), dtype="<i2").reshape(sy1 - sy0, self.n_samples, 2)
            a, b = max(y0, sy0), min(y1, sy1)
            part = raw[a - sy0 : b - sy0].astype(np.float32)
            out[a - y0 : b - y0] = part[..., 0] + 1j * part[..., 1]
        return out


def load_geogrid(path: Path) -> dict[str, np.ndarray]:
    """Сітка геоприв'язки підсмуги: line, pixel, lat, lon (масиви однакової довжини)."""
    root = ET.parse(str(path)).getroot()
    pts = root.findall("geolocationGrid/geolocationGridPointList/geolocationGridPoint")
    g = {k: np.array([float(p.find(t).text) for p in pts]) for k, t in
         (("line", "line"), ("pixel", "pixel"), ("lat", "latitude"), ("lon", "longitude"))}
    return g


def fit_inverse_geo(g: dict, lat0: float, lon0: float, margin: float = 0.4):
    """Квадратична апроксимація (lat, lon) -> (line, pixel) у околі точки. Повертає (функція, rms_лінії, rms_пікселі)."""
    m = (np.abs(g["lat"] - lat0) < margin) & (np.abs(g["lon"] - lon0) < margin * 1.5)
    if m.sum() < 8:
        return None
    dx, dy = (g["lon"][m] - lon0), (g["lat"][m] - lat0)

    def basis(x, y):
        return np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], -1)

    A = basis(dx, dy)
    cl, *_ = np.linalg.lstsq(A, g["line"][m], rcond=None)
    cp, *_ = np.linalg.lstsq(A, g["pixel"][m], rcond=None)
    rl = float(np.sqrt(np.mean((A @ cl - g["line"][m]) ** 2)))
    rp = float(np.sqrt(np.mean((A @ cp - g["pixel"][m]) ** 2)))

    def fn(lat, lon):
        B = basis(np.asarray(lon) - lon0, np.asarray(lat) - lat0)
        return B @ cl, B @ cp

    return fn, rl, rp
