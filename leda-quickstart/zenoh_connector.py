"""Forward individual KUKSA vehicle sensor updates to Zenoh.

Each received KUKSA value becomes one JSON message:
    {"vehicleId": "sdv1", "timestamp": "...", "signal": "...", "value": 230}

Run on Windows for testing:
    python zenoh_connector.py --host 127.0.0.1 --port 55555 --connect tcp/127.0.0.1:7447

Inside Leda, the KUKSA Databroker uses port 30555.
"""
import argparse
import datetime
import json
import logging
import time

import zenoh
from kuksa_client.grpc import VSSClient

from mock_vehicle_sensors import EXTRA_SIGNALS, SIGNALS

# KUKSA VSS paths mapped to stable JSON signal names.
# Add CARLA paths here once their registered VSS names are confirmed.
PATH_TO_SIGNAL = {
    SIGNALS["front left"]: "front_left_tire_kpa",
    SIGNALS["front right"]: "front_right_tire_kpa",
    SIGNALS["rear left"]: "rear_left_tire_kpa",
    SIGNALS["rear right"]: "rear_right_tire_kpa",
}
PATH_TO_SIGNAL.update({settings[0]: name for name, settings in EXTRA_SIGNALS.items()})

log = logging.getLogger("zenoh-connector")


def build_message(vehicle_id, signal, value, now=None):
    """Build a JSON-compatible record for one sensor reading."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return {
        "vehicleId": vehicle_id,
        "timestamp": now.isoformat(),
        "signal": signal,
        "value": value,
    }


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
                    log.info("Subscribed to KUKSA at %s:%s", host, port)
                    # Each KUKSA update can contain one or several paths.
                    for updates in client.subscribe_current_values(list(PATH_TO_SIGNAL)):
                        for path, datapoint in updates.items():
                            if path not in PATH_TO_SIGNAL or datapoint is None or datapoint.value is None:
                                continue
                            msg = build_message(vehicle_id, PATH_TO_SIGNAL[path], datapoint.value)
                            publisher.put(json.dumps(msg))
                            log.info("sent %s=%s", msg["signal"], msg["value"])
            except KeyboardInterrupt:
                raise
            except Exception as error:
                log.warning("KUKSA unavailable (%s); retrying in 3 seconds", error)
                time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555)
    parser.add_argument("--vehicle-id", default="sdv1")
    parser.add_argument("--connect", default=None, help="Zenoh router, e.g. tcp/127.0.0.1:7447")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    run(args.host, args.port, args.vehicle_id, args.connect)


if __name__ == "__main__":
    main()
