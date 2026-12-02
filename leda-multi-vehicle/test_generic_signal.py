import datetime
import json
from types import SimpleNamespace

import generic_signal
from generic_signal import Drift, build_message, topic_for


def test_message_carries_signal_name_and_value():
    now = datetime.datetime(2026, 11, 29, 12, 0, tzinfo=datetime.timezone.utc)
    msg = build_message("sdv1", "Vehicle.Speed", 42.0, now)
    assert msg == {
        "vehicleId": "sdv1",
        "timestamp": "2026-11-29T12:00:00+00:00",
        "signal": "Vehicle.Speed",
        "value": 42.0,
    }


def test_topic_replaces_dots_so_zenoh_sees_one_key_level():
    # '/' is Zenoh's delimiter; dots must not become extra levels.
    assert topic_for("Vehicle.Speed") == "vehicle_speed"
    assert topic_for("Vehicle.Cabin.HVAC.AmbientAirTemperature") == (
        "vehicle_cabin_hvac_ambientairtemperature")
    assert "/" not in topic_for("Vehicle.Powertrain.Battery.StateOfCharge.Current")


def test_drift_stays_near_its_midpoint():
    d = Drift(50.0, seed=1)
    values = [d.next_value() for _ in range(200)]
    assert all(30 < v < 70 for v in values), f"drifted away: min={min(values)} max={max(values)}"


def test_bridge_publishes_each_update_on_the_signal_key(monkeypatch):
    published = []

    class Publisher:
        def put(self, payload):
            published.append(json.loads(payload))

    class Session:
        def declare_publisher(self, key):
            assert key == "sdv/sdv1/vehicle_speed"
            return Publisher()

        def close(self):
            pass

    class Client:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def subscribe_current_values(self, signals):
            assert signals == ["Vehicle.Speed"]
            yield {"Vehicle.Speed": SimpleNamespace(value=41.0)}
            yield {"Vehicle.Speed": None}            # no value yet: skipped
            yield {"Vehicle.Speed": SimpleNamespace(value=43.5)}
            raise KeyboardInterrupt

    monkeypatch.setattr(generic_signal, "open_zenoh", lambda connect: Session())
    monkeypatch.setattr(generic_signal, "VSSClient", Client)
    generic_signal.bridge("localhost", 55555, "Vehicle.Speed", "sdv1", None)

    assert [m["value"] for m in published] == [41.0, 43.5]
    assert all(m["signal"] == "Vehicle.Speed" for m in published)


def test_bridge_works_for_a_different_signal(monkeypatch):
    """The point of the module: nothing is specific to one signal."""
    published = []

    class Publisher:
        def put(self, payload):
            published.append(json.loads(payload))

    class Session:
        def declare_publisher(self, key):
            assert key == "sdv/sdv2/vehicle_cabin_hvac_ambientairtemperature"
            return Publisher()

        def close(self):
            pass

    class Client:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def subscribe_current_values(self, signals):
            yield {"Vehicle.Cabin.HVAC.AmbientAirTemperature": SimpleNamespace(value=21.5)}
            raise KeyboardInterrupt

    monkeypatch.setattr(generic_signal, "open_zenoh", lambda connect: Session())
    monkeypatch.setattr(generic_signal, "VSSClient", Client)
    generic_signal.bridge(
        "localhost", 55555, "Vehicle.Cabin.HVAC.AmbientAirTemperature", "sdv2", None)

    assert published[0]["value"] == 21.5


def test_float32_noise_is_rounded_but_ints_are_untouched():
    # Vehicle.Speed is a VSS float: 51.09 comes back widened to float64.
    msg = build_message("sdv1", "Vehicle.Speed", 51.09000015258789)
    assert msg["value"] == 51.09
    # Tire pressure is a uint16 and must stay exactly as read.
    pressure = build_message("sdv1", "Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure", 230)
    assert pressure["value"] == 230
    assert isinstance(pressure["value"], int)
