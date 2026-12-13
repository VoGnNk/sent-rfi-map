"""Модель теплового шуму Sentinel-1 з анотації noise-*.xml: N(рядок, колонка) в одиницях DN² (як |DN|² знімка).

N = noiseRangeLut(рядок, колонка) * noiseAzimuthLut(рядок) для піддіапазону, у який потрапляє колонка.
Абсолютний рівень шуму потрібен, щоб міряти підняття шумового дна завадою НЕ відносно сусідніх рядків (широка смуга
піднімає й свого «сусіда»), а відносно того, яким дно має бути за паспортом приладу.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from defusedxml import ElementTree as SafeET

MAX_XML = 50 * 1024 * 1024


@dataclass
class NoiseModel:
    range_lines: np.ndarray      # (K,) рядки векторів дальності
    range_lut: np.ndarray        # (K, W) шум по колонках для кожного вектора
    swaths: list[tuple[int, int, np.ndarray, np.ndarray]]  # (перша колонка, остання, рядки, значення) для кожного піддіапазону
    width: int

    def at(self, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
        """Шум для сітки rows × cols (рядки й колонки як індекси знімка). Повертає (len(rows), len(cols))."""
        rows = np.asarray(rows, float)
        cols = np.asarray(cols, int)
        k = np.clip(np.searchsorted(self.range_lines, rows, side="right") - 1, 0, len(self.range_lines) - 2)
        l0, l1 = self.range_lines[k], self.range_lines[k + 1]
        t = np.clip((rows - l0) / np.maximum(l1 - l0, 1), 0, 1)[:, None]
        r = self.range_lut[k][:, cols] * (1 - t) + self.range_lut[k + 1][:, cols] * t
        a = np.ones((len(rows), len(cols)), np.float64)
        for c0, c1, lines, lut in self.swaths:
            m = (cols >= c0) & (cols <= c1)
            if m.any():
                a[:, m] = np.interp(rows, lines, lut)[:, None]
        return r * a


def _floats(text: str | None) -> np.ndarray:
    return np.array((text or "").split(), dtype=np.float64)


def load_noise(path: Path, width: int) -> NoiseModel:
    data = Path(path).read_bytes()
    if len(data) > MAX_XML:
        raise ValueError("Файл шуму завеликий")
    root = SafeET.fromstring(data, forbid_dtd=True)
    lines, luts = [], []
    cols = np.arange(width)
    for v in root.iter("noiseRangeVector"):
        px = _floats(v.findtext("pixel"))
        lut = _floats(v.findtext("noiseRangeLut"))
        if len(px) != len(lut) or len(px) < 2:
            continue
        lines.append(int(v.findtext("line")))
        luts.append(np.interp(cols, px, lut))
    if len(lines) < 2:
        raise ValueError("У файлі шуму нема векторів дальності")
    order = np.argsort(lines)
    swaths = []
    for v in root.iter("noiseAzimuthVector"):
        ln = _floats(v.findtext("line"))
        lut = _floats(v.findtext("noiseAzimuthLut"))
        if len(ln) != len(lut) or len(ln) < 2:
            continue
        swaths.append((int(v.findtext("firstRangeSample")), int(v.findtext("lastRangeSample")), ln, lut))
    return NoiseModel(np.array(lines, float)[order], np.array(luts)[order], swaths, width)
