"""Класифікатор сигналів RAW на синтетичних рядках (без мережі й файлів)."""
import numpy as np

from rfi_probe.features import ECHO_FS
from rfi_probe.signals import HOP, WIN, _stft, classify_line

FS, N, K_OWN = ECHO_FS["iw2"], 22000, 0.779


def run(sig):
    rng = np.random.default_rng(3)
    x = (rng.normal(size=N) + 1j * rng.normal(size=N) + sig).astype(np.complex64)
    f = np.fft.fftshift(np.fft.fftfreq(WIN, 1 / FS))
    b = np.abs(f) < 23
    q = _stft(x[None])[0][:, b]
    q = 10 * np.log10(q / np.median(q, axis=1, keepdims=True))
    return classify_line(q, f[b], HOP / FS, K_OWN)


T = np.arange(N) / FS  # мкс


def tone(freq):
    return 3 * np.exp(2j * np.pi * np.cumsum(np.broadcast_to(freq, N)) / FS)


def saw(period, lo=-20.0, hi=18.0, shift=0.0):
    return tone(lo + (hi - lo) * (((T + shift) % period) / period))


def test_noise_has_no_structure():
    c = run(0)
    assert not c["cw"] and not c["sweep"] and not c["pulse"]


def test_cw_frequency():
    c = run(tone(10.0))
    assert abs(c["cw"][0][0] - 10.0) < 0.1 and not c["sweep"]


def test_sweep_period_and_slope():
    s = run(saw(150))["sweep"]
    assert s and abs(s["period"] - 150) < 6 and abs(s["up"] - 38 / 150) < 0.03


def test_overlapping_sweeps_are_not_noise():
    assert run(saw(150) + saw(133, shift=40) + saw(170, shift=90))["sweep"]


def test_pulse():
    c = run(np.where((T > 100) & (T < 160), tone(-5 + 0.06 * (T - 100)), 0) * 2)
    assert len(c["pulse"]) == 1 and abs(c["pulse"][0]["dur"] - 60) < 8 and not c["sweep"]


def test_own_echo_is_ignored():
    c = run(np.where((T > 100) & (T < 155), tone(-22 + K_OWN * (T - 100)), 0))
    assert not c["pulse"] and not c["sweep"]
