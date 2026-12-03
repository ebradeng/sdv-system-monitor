import datetime
import json
from types import SimpleNamespace

from mock_vehicle_sensors import EXTRA_SIGNALS, SIGNALS
import zenoh_connector
from zenoh_connector import PATH_TO_SIGNAL, build_message

BATTERY = EXTRA_SIGNALS["battery_charge_pct"][0]
WASHER = EXTRA_SIGNALS["washer_fluid_pct"][0]


def test_message_is_one_signal_with_vehicle_id_and_time():
    now = datetime.datetime(2026, 10, 16, 15, 0, tzinfo=datetime.timezone.utc)
    assert build_message("3", "front_left_tire_kpa", 230, now) == {
        "vehicleId": "3",
        "timestamp": "2026-10-16T15:00:00+00:00",
        "signal": "front_left_tire_kpa",
        "value": 230,
    }


def test_signal_names_match_the_dashboard():
    assert sorted(PATH_TO_SIGNAL.values()) == sorted([
        "front_left_tire_kpa", "front_right_tire_kpa", "rear_left_tire_kpa", "rear_right_tire_kpa",
        "battery_charge_pct", "cabin_temp_c", "brake_fluid_front_left_pct", "washer_fluid_pct",
    ])


def fake_session(published, expected_key):
    class Publisher:
        def put(self, payload):
            published.append(json.loads(payload))

    class Session:
        def declare_publisher(self, key):
            assert key == expected_key
            return Publisher()

        def close(self):
            pass

    return Session()


def test_each_reading_becomes_its_own_message(monkeypatch):
    published = []
    tires = list(SIGNALS.values())

    class Client:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_metadata(self, paths):
            return {p: object() for p in paths}

        def subscribe_current_values(self, paths):
            yield {tires[0]: SimpleNamespace(value=230), tires[2]: None}  # rear left not known yet
            yield {BATTERY: SimpleNamespace(value=84.9)}
            yield {tires[2]: SimpleNamespace(value=228)}  # rear left arrives late
            raise KeyboardInterrupt

    monkeypatch.setattr(zenoh_connector, "open_zenoh", lambda connect: fake_session(published, "sdv/3/sensor"))
    monkeypatch.setattr(zenoh_connector, "VSSClient", Client)
    zenoh_connector.run("localhost", 30555, "3", None)
    assert [(m["signal"], m["value"]) for m in published] == [
        ("front_left_tire_kpa", 230), ("battery_charge_pct", 84.9), ("rear_left_tire_kpa", 228)
    ]
    assert all(m["vehicleId"] == "3" for m in published)


def test_unknown_paths_are_skipped_and_the_rest_still_subscribe(monkeypatch):
    subscribed = []

    class Client:
        def __init__(self, host, port):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_metadata(self, paths):
            if paths == [WASHER]:
                raise Exception("Path not found")
            return {p: object() for p in paths}

        def subscribe_current_values(self, paths):
            subscribed.extend(paths)
            raise KeyboardInterrupt
            yield  # pragma: no cover

    monkeypatch.setattr(zenoh_connector, "open_zenoh", lambda connect: fake_session([], "sdv/4/sensor"))
    monkeypatch.setattr(zenoh_connector, "VSSClient", Client)
    zenoh_connector.run("localhost", 30555, "4", None)
    assert WASHER not in subscribed
    assert len(subscribed) == len(PATH_TO_SIGNAL) - 1
