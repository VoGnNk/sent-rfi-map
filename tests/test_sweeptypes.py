import pytest

from rfi_probe import sweeptypes as s


def rows(rate, n=20, t0=0.0, iw="iw1", jitter=0.0, period=150.0):
    return [dict(t=t0 + i * 0.01, iw=iw, sweep=dict(up=rate * (1 + jitter * (-1) ** i), down=None, period=period)) for i in range(n)]


@pytest.mark.parametrize("k", range(4))
def test_each_centre_is_its_own_type(k):
    b = s.bursts(rows(s.CENTRES[k], jitter=0.005))
    assert len(b) == 1 and b[0]["kind"] == k and b[0]["period"] == 150


def test_rates_between_types_are_not_forced_into_one():
    assert s.kind(0.434) is None and s.kind(0.2) is None and s.kind(0.7) is None


def test_types_do_not_overlap():
    for a, b in zip(s.CENTRES, s.CENTRES[1:]):
        assert a * (1 + s.WIDTH) <= b * (1 - s.WIDTH)


def test_short_or_messy_bursts_are_skipped():
    assert s.bursts(rows(0.348, n=7)) == [] and s.bursts(rows(0.4, jitter=0.1)) == []


def test_swaths_and_pauses_split_bursts():
    b = s.bursts(rows(0.348) + rows(0.538, t0=5) + rows(0.474, iw="iw2"))
    assert s.counts(b) == [1, 0, 1, 1]


def test_no_sweep_and_missing_values():
    assert s.bursts([]) == [] and s.bursts([dict(t=0.0, iw="iw1", sweep=None)]) == []
    assert s.bursts([dict(t=i * .01, iw="iw1", sweep=dict(up=None, down=None, period=None)) for i in range(20)]) == []
