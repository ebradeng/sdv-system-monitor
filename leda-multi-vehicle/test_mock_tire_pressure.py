import random

import pytest

from mock_tire_pressure import NORMAL_KPA, SIGNALS, TirePressureMock, next_delay, parse_car


def test_values_are_whole_numbers():
    tire = TirePressureMock(seed=1)
    assert all(isinstance(tire.next_value(), int) for _ in range(100))


def test_values_stay_near_normal():
    tire = TirePressureMock(seed=2)
    assert all(abs(tire.next_value() - NORMAL_KPA) < 20 for _ in range(1000))


def test_values_change():
    tire = TirePressureMock(seed=3)
    assert len({tire.next_value() for _ in range(50)}) > 1


def test_four_tires():
    assert len(set(SIGNALS.values())) == 4


def test_delays_are_mostly_short_and_sometimes_late():
    rng = random.Random(4)
    delays = [next_delay(rng) for _ in range(1000)]
    assert all(0.5 <= d <= 6 for d in delays)
    late = sum(d >= 3 for d in delays)
    assert 0 < late < 200  # about 10% late


def test_parse_car():
    assert parse_car("sdv2:55655") == ("sdv2", 55655)
    for bad in ["sdv2", ":55655", "sdv2:abc"]:
        with pytest.raises(Exception):
            parse_car(bad)
