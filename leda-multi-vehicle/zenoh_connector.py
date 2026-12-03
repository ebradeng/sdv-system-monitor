"""Forward individual Kuksa vehicle sensor updates to Zenoh.

Each Kuksa value becomes one JSON message, the same format as
leda-quickstart/zenoh_connector.py on the feature/splunk-dashboard branch:

    Zenoh key:  sdv/<vehicle-id>/sensor
    Payload:    {"vehicleId": "3", "timestamp": "...", "signal": "front_left_tire_kpa", "value": 230}

Signals: the four tires (front_left_tire_kpa, front_right_tire_kpa,
rear_left_tire_kpa, rear_right_tire_kpa), battery_charge_pct, cabin_temp_c,
brake_fluid_front_left_pct and washer_fluid_pct. The dashboard keeps the
latest value of each signal per vehicleId, so readings can arrive one at a
time or late, and vehicles never mix.

Only paths the vehicle's Kuksa knows are subscribed to, so one unsupported
signal doesn't stop the others.

Run:  python zenoh_connector.py --port 30555 --vehicle-id 3 --connect tcp/127.0.0.1:7447
"""
import argparse
import datetime
import json
import logging
import time

import zenoh
from kuksa_client.grpc import VSSClient

from mock_vehicle_sensors import EXTRA_SIGNALS, SIGNALS

# Kuksa VSS paths mapped to stable JSON signal names.
PATH_TO_SIGNAL = {
    SIGNALS["front left"]: "front_left_tire_kpa",
    SIGNALS["front right"]: "front_right_tire_kpa",
    SIGNALS["rear left"]: "rear_left_tire_kpa",
    SIGNALS["rear right"]: "rear_right_tire_kpa",
}
PATH_TO_SIGNAL.update({settings[0]: name for name, settings in EXTRA_SIGNALS.items()})

log = logging.getLogger("zenoh-connector")


def build_message(vehicle_id, signal, value, now=None):
    """One JSON record for one sensor reading."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return {
        "vehicleId": vehicle_id,
        "timestamp": now.isoformat(),
        "signal": signal,
        "value": value,
    }


def known_paths(client, paths):
    """The paths this Kuksa has metadata for; logs the ones it doesn't know."""
    known = []
    for path in paths:
        try:
            client.get_metadata([path])
            known.append(path)
        except Exception as error:  # VSSClientError when the path isn't in this Kuksa's VSS tree
            log.warning("Kuksa doesn't know %s (%s); not subscribing to %s",
                        path, error, PATH_TO_SIGNAL[path])
    return known


def open_zenoh(connect=None, listen=None):
    conf = zenoh.Config()
    if connect:
        conf.insert_json5("mode", '"client"')
        conf.insert_json5("connect/endpoints", json.dumps([connect]))
    if listen:
        conf.insert_json5("listen/endpoints", json.dumps([listen]))
    return zenoh.open(conf)


def run(host, port, vehicle_id, connect):
    key = f"sdv/{vehicle_id}/sensor"
    session = open_zenoh(connect=connect)
    publisher = session.declare_publisher(key)
    log.info("Publishing individual sensor updates on %s", key)
    try:
        while True:
            try:
                with VSSClient(host, port) as client:
                    paths = known_paths(client, list(PATH_TO_SIGNAL))
                    if not paths:
                        raise RuntimeError("Kuksa knows none of the sensor paths")
                    log.info("Subscribed to %d signals in Kuksa at %s:%s", len(paths), host, port)
                    # Each Kuksa update can contain one or several paths.
                    for updates in client.subscribe_current_values(paths):
                        for path, datapoint in updates.items():
                            if path not in PATH_TO_SIGNAL or datapoint is None or datapoint.value is None:
                                continue
                            msg = build_message(vehicle_id, PATH_TO_SIGNAL[path], datapoint.value)
                            publisher.put(json.dumps(msg))
                            log.info("sent %s=%s", msg["signal"], msg["value"])
            except KeyboardInterrupt:
                raise
            except Exception as error:  # Kuksa not up yet or connection dropped
                log.warning("Kuksa unavailable (%s); retrying in 3 seconds", error)
                time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555,
                        help="Kuksa Databroker port: 55555 local, 30555 inside Leda")
    parser.add_argument("--vehicle-id", default="3")
    parser.add_argument("--connect", default=None, help="Zenoh router, e.g. tcp/127.0.0.1:7447")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    run(args.host, args.port, args.vehicle_id, args.connect)


if __name__ == "__main__":
    main()
