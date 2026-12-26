import copy

import numpy as np

from rfi_probe import ground as g


def scene(day, bump=0.0, kinds=()):
    """Море 0 дБ перші 15 с, далі суша 8 дБ; bump: додаткова завада на 20-22 с."""
    rows = []
    for i in range(1500):
        t = i * 0.02
        e = (0.0 if t < 15 else 8.0) + (bump if 20 <= t < 22 else 0)
        rows.append({"t": day * 86400 + t, "iw": f"iw{i % 3 + 1}", "E": e, "kinds": list(kinds) or (["noise"] if e >= 6 else [])})
    return rows


def run(last, n=5):
    rows = [scene(12 * k) for k in range(n)] + [last]
    sc = {str(i): g.profile(r) for i, r in enumerate(rows)}
    key = str(n); base = g.baseline(key, sc); out = copy.deepcopy(last); g.clean_noise(out, base, sc[key]["t0"])
    return base, out


def test_land_echo_is_not_noise():
    base, out = run(scene(12 * 9))
    assert abs(base[0, 100] - 8) < 0.1 and base[0, 10] == 0
    assert not any(r["kinds"] for r in out)


def test_real_noise_stays():
    _, out = run(scene(12 * 9, bump=12))
    t = np.array([r["t"] - 12 * 9 * 86400 for r in out if "noise" in r["kinds"]])
    assert len(t) and t.min() >= 19.9 and t.max() <= 22.1


def test_shaped_signal_untouched_and_no_reference():
    _, out = run(scene(12 * 9, kinds=("sweep",)))
    assert all(r["kinds"] == ["sweep"] for r in out)
    base, out = run(scene(12 * 9), n=2)
    assert base is None and not any(r["kinds"] for r in out)
