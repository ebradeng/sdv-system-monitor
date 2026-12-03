import random

import pytest

import mock_vehicle_sensors
from mock_vehicle_sensors import (EXTRA_SIGNALS, NORMAL_KPA, SIGNALS, SensorMock, TirePressureMock,
                                  next_delay, parse_car, unsupported_signal, vehicle_signals, write)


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
    assert all(2 <= d <= 12 for d in delays)
    late = sum(d >= 8 for d in delays)
    assert 0 < late < 200  # about 10% late


def test_parse_car():
    assert parse_car("vehicle 4:55655") == ("vehicle 4", 55655)
    for bad in ["sdv2", ":55655", "sdv2:abc"]:
        with pytest.raises(Exception):
            parse_car(bad)


def test_every_vehicle_has_tires_and_the_ev_sensors():
    assert sorted(vehicle_signals()) == sorted(list(SIGNALS) + list(EXTRA_SIGNALS))


def test_ev_sensors_stay_in_range():
    for name, (_, *settings) in EXTRA_SIGNALS.items():
        sensor = SensorMock(*settings, seed=5)
        minimum, maximum = settings[3], settings[4]
        assert all(minimum <= sensor.next_value() <= maximum for _ in range(5000)), name


def test_battery_slowly_drains():
    sensor = SensorMock(*EXTRA_SIGNALS["battery_charge_pct"][1:], seed=6)
    first = sensor.next_value()
    assert all(sensor.next_value() <= first for _ in range(100))


def test_unsupported_signal_is_dropped_and_others_keep_going(capsys):
    class Client:
        def set_current_values(self, values):
            if EXTRA_SIGNALS["washer_fluid_pct"][0] in values:
                raise Exception("Path not found")

    signals = vehicle_signals()
    car = ("vehicle 3", Client(), signals)
    write(car, "washer_fluid_pct")
    write(car, "front left")
    assert "washer_fluid_pct" not in signals and "front left" in signals
    out = capsys.readouterr().out
    assert "does not support washer_fluid_pct" in out and "vehicle 3 front left:" in out


def test_other_errors_are_not_treated_as_unsupported():
    assert unsupported_signal(Exception("Path not found"))
    assert not unsupported_signal(Exception("connection refused"))
