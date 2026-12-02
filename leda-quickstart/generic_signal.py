"""Mock sensor and Zenoh connector for one arbitrary VSS signal.

The tire-pressure path in this folder is hardwired to four wheels: it waits for
all four values and nests them under "tirePressure_kPa". That shape does not
generalise, so this module carries a single signal of any VSS path instead, to
show the pipeline is not specific to tire pressure.

Zenoh key:  sdv/<vehicle-id>/<topic>
Payload:    {"vehicleId": "sdv1", "timestamp": "...",
             "signal": "Vehicle.Speed", "value": 42.0}

Feed a signal into Kuksa:
    python generic_signal.py feed --signal Vehicle.Exterior.AirTemperature --port 55555

Publish it from Kuksa to Zenoh:
    python generic_signal.py bridge --signal Vehicle.Exterior.AirTemperature --port 55555
"""
import argparse
import datetime
import json
import logging
import random
import time

import zenoh
from kuksa_client.grpc import Datapoint, VSSClient

log = logging.getLogger("generic-signal")

DEFAULT_SIGNAL = "Vehicle.Exterior.AirTemperature"


def topic_for(signal):
    """Zenoh topic segment for a VSS path: Vehicle.Speed -> vehicle_speed.

    Zenoh treats '/' as a key delimiter, so dots become underscores rather than
    silently splitting one signal across several key levels.
    """
    return signal.replace(".", "_").lower()


def build_message(vehicle_id, signal, value, now=None):
    """One reading as the JSON published over Zenoh.

    VSS floats are 32-bit, so a value written as 51.09 reads back as
    51.09000015258789 once widened to a Python float. That is only
    representation noise, and it makes the payload hard to read downstream,
    so floats are rounded to a sensible number of decimals. Ints are left
    alone: tire pressure in kPa is a uint16 and must stay exact.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if isinstance(value, float):
        value = round(value, 3)
    return {
        "vehicleId": vehicle_id,
        "timestamp": now.isoformat(),
        "signal": signal,
        "value": value,
    }


class Drift:
    """A value that wanders around a midpoint, so readings look plausible."""

    def __init__(self, start, step=2.0, pull=0.05, seed=None):
        self.start = start
        self.value = start
        self.step = step
        self.pull = pull
        self.random = random.Random(seed)

    def next_value(self):
        self.value += self.random.uniform(-self.step, self.step)
        self.value += (self.start - self.value) * self.pull
        return round(self.value, 2)


def open_zenoh(connect=None, listen=None):
    conf = zenoh.Config()
    if connect:
        conf.insert_json5("connect/endpoints", json.dumps([connect]))
    if listen:
        conf.insert_json5("listen/endpoints", json.dumps([listen]))
    return zenoh.open(conf)


def feed(host, port, signal, start, interval):
    """Write one drifting signal into Kuksa, once per interval."""
    source = Drift(start)
    while True:
        try:
            with VSSClient(host, port) as client:
                log.info("Connected to Kuksa at %s:%s, writing %s", host, port, signal)
                while True:
                    value = source.next_value()
                    client.set_current_values({signal: Datapoint(value)})
                    log.info("%s = %s", signal, value)
                    time.sleep(interval)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            log.warning("Can't reach Kuksa (%s); retrying in 3 s", exc)
            time.sleep(3)


def bridge(host, port, signal, vehicle_id, connect):
    """Subscribe to one Kuksa signal and republish each update over Zenoh."""
    key = f"sdv/{vehicle_id}/{topic_for(signal)}"
    session = open_zenoh(connect)
    publisher = session.declare_publisher(key)
    log.info("Zenoh ready, publishing on '%s'%s", key, f" via {connect}" if connect else "")
    try:
        while True:
            try:
                with VSSClient(host, port) as client:
                    log.info("Subscribed to %s at %s:%s", signal, host, port)
                    for updates in client.subscribe_current_values([signal]):
                        dp = updates.get(signal)
                        if dp is None or dp.value is None:
                            continue
                        msg = build_message(vehicle_id, signal, dp.value)
                        publisher.put(json.dumps(msg))
                        log.info("sent %s = %s", signal, dp.value)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                log.warning("Databroker unavailable (%s); retrying in 3 s", exc)
                time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--host", default="127.0.0.1", help="Kuksa Databroker host")
    common.add_argument("--port", type=int, default=55555,
                        help="Kuksa port: 55555 from the host, 30555 inside Leda")
    common.add_argument("--signal", default=DEFAULT_SIGNAL, help="VSS path to carry")

    p_feed = sub.add_parser("feed", parents=[common], help="write the signal into Kuksa")
    p_feed.add_argument("--start", type=float, default=20.0, help="value to drift around")
    p_feed.add_argument("--interval", type=float, default=1.0, help="seconds between writes")

    p_bridge = sub.add_parser("bridge", parents=[common], help="Kuksa -> Zenoh")
    p_bridge.add_argument("--vehicle-id", default="sdv1")
    p_bridge.add_argument("--connect", default=None,
                          help="Zenoh endpoint to connect to, e.g. tcp/10.0.2.2:7447")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    if args.mode == "feed":
        feed(args.host, args.port, args.signal, args.start, args.interval)
    else:
        bridge(args.host, args.port, args.signal, args.vehicle_id, args.connect)


if __name__ == "__main__":
    main()
