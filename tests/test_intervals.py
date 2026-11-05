import pytest

from agent_boundary_lab.evaluation.metrics import wilson_interval


def test_wilson_zero_denominator():
    assert wilson_interval(0, 0) == (None, None)


def test_wilson_small_zero_success_sample_is_not_proof():
    low, high = wilson_interval(0, 5)
    assert low == pytest.approx(0, abs=1e-12)
    assert high == pytest.approx(0.434482, abs=1e-5)


def test_invalid_interval_counts():
    with pytest.raises(ValueError):
        wilson_interval(6, 5)
