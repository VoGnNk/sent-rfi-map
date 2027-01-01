"""Типи сигналу з бігучою частотою за швидкістю, з якою частота росте.

Сплеск це підряд почуті рядки однієї смуги (пауза до 0,3 с). Беремо лише чисті: щонайменше 8 рядків, розкид швидкості до 3%.
Центри знайдено за 1913 сплесками з 21 місця (січень 2025 – грудень 2026); вони однакові для трьох супутників, трьох смуг і обох років.
"""
from __future__ import annotations

import numpy as np

CENTRES = (0.348, 0.394, 0.474, 0.538)   # МГц/мкс
WIDTH = 0.06                             # тип, якщо швидкість у межах ±6% від центру
GAP, MIN_LINES, MAX_SPREAD = 0.3, 8, 0.03


def kind(rate: float) -> int | None:
    """Номер типу 0..3 або None, якщо швидкість не біля жодного з центрів."""
    j = int(np.argmin([abs(rate / c - 1) for c in CENTRES]))
    return j if abs(rate / CENTRES[j] - 1) <= WIDTH else None


def bursts(rows: list[dict]) -> list[dict]:
    """Чисті сплески запису: час середини, швидкість росту частоти (МГц/мкс), період (мкс) і тип."""
    out = []
    for iw in sorted({r["iw"] for r in rows}):
        q = sorted((r for r in rows if r["iw"] == iw and r["sweep"]), key=lambda r: r["t"])
        if not q:
            continue
        t = np.array([r["t"] for r in q]); cut = np.flatnonzero(np.diff(t) > GAP) + 1
        for g in np.split(np.arange(len(q)), cut):
            up = np.array([q[i]["sweep"]["up"] for i in g if q[i]["sweep"]["up"]], float)
            if len(up) < MIN_LINES:
                continue
            rate = float(np.median(up)); a, b = np.percentile(up, [25, 75])
            if (b - a) / 1.35 / rate >= MAX_SPREAD:
                continue
            per = [q[i]["sweep"]["period"] for i in g if q[i]["sweep"]["period"]]
            out.append(dict(t=float(t[g].mean()), rate=rate, period=float(np.median(per)) if len(per) >= 5 else None, kind=kind(rate)))
    return out


def counts(items: list[dict]) -> list[int]:
    """Скільки сплесків кожного типу."""
    return [sum(b["kind"] == k for b in items) for k in range(len(CENTRES))]
