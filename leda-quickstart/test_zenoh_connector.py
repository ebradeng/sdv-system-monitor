"""Tests for the individual sensor event format and KUKSA to Zenoh forwarding."""
import datetime
import json
from types import SimpleNamespace

import zenoh_connector
from mock_vehicle_sensors import EXTRA_SIGNALS, SIGNALS
from zenoh_connector import PATH_TO_SIGNAL, build_message


def test_mapping_matches_all_eight_mock_sensors():
    assert len(PATH_TO_SIGNAL) == 8
    assert set(PATH_TO_SIGNAL) == set(SIGNALS.values()) | {
        settings[0] for settings in EXTRA_SIGNALS.values()
    }
    assert PATH_TO_SIGNAL[SIGNALS["front left"]] == "front_left_tire_kpa"


def test_message_contains_one_sensor_value():
    now = datetime.datetime(2026, 12, 2, 3, 0, tzinfo=datetime.timezone.utc)
    msg = build_message("sdv1", "battery_charge_pct", 84.9, now)
    assert msg == {
        "vehicleId": "sdv1",
        "timestamp": "2026-12-02T03:00:00+00:00",
        "signal": "battery_charge_pct",
        "value": 84.9,
    }


def test_updates_are_published_separately_without_waiting(monkeypatch):
    published = []
    tire = SIGNALS["front left"]
    battery = EXTRA_SIGNALS["battery_charge_pct"][0]

    class Session:
        def declare_publisher(self, key):
            assert key == "sdv/sdv1/sensor"
            return SimpleNamespace(put=lambda payload: published.append(json.loads(payload)))

        def close(self):
            pass

    class Client:
        def __init__(self, host, port):
            assert (host, port) == ("localhost", 30555)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def subscribe_current_values(self, paths):
            assert tire in paths and battery in paths
            yield {tire: SimpleNamespace(value=229)}
            yield {battery: SimpleNamespace(value=84.9)}
            raise KeyboardInterrupt

    monkeypatch.setattr(zenoh_connector, "open_zenoh", lambda connect=None: Session())
    monkeypatch.setattr(zenoh_connector, "VSSClient", Client)
    zenoh_connector.run("localhost", 30555, "sdv1", None)
    assert [(event["signal"], event["value"]) for event in published] == [
        ("front_left_tire_kpa", 229),
        ("battery_charge_pct", 84.9),
    ]


def test_zenoh_client_mode_when_connecting(monkeypatch):
    settings = {}

    class Config:
        def insert_json5(self, key, value):
            settings[key] = json.loads(value)

    monkeypatch.setattr(zenoh_connector.zenoh, "Config", Config)
    monkeypatch.setattr(zenoh_connector.zenoh, "open", lambda config: config)
    zenoh_connector.open_zenoh(connect="tcp/127.0.0.1:7447")
    assert settings == {
        "mode": "client",
        "connect/endpoints": ["tcp/127.0.0.1:7447"],
    }
