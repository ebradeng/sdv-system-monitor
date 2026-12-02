"""Mock tire pressure sensor.

Sends fake tire pressure readings to the Kuksa Databroker. Each tire is sent
on its own at a random moment (about every 2-6 s, like a real tire sensor),
and now and then a tire is late (8-12 s), like a sensor that drops a reading.

One run can feed several vehicles: each vehicle is its own Leda with its own
Kuksa, so give one --car NAME:PORT per vehicle and the readings alternate
between them. The vehicle ID itself is added later by the connector in that
vehicle's Leda; NAME here is only a label for the printout.

Usage:  python mock_tire_pressure.py --port 30555
        python mock_tire_pressure.py --car sdv1:55555 --car sdv2:55655
        python mock_tire_pressure.py --port 30555 --together   # all four once a second
"""
import argparse
import random
import time
from contextlib import ExitStack

from kuksa_client.grpc import Datapoint, VSSClient

SIGNALS = {
    "front left": "Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure",
    "front right": "Vehicle.Chassis.Axle.Row1.Wheel.Right.Tire.Pressure",
    "rear left": "Vehicle.Chassis.Axle.Row2.Wheel.Left.Tire.Pressure",
    "rear right": "Vehicle.Chassis.Axle.Row2.Wheel.Right.Tire.Pressure",
}

NORMAL_KPA = 230  # normal car tire pressure
LATE_CHANCE = 0.1  # how often a tire reading comes late


class TirePressureMock:
    """Produces tire pressure values that drift a little around NORMAL_KPA."""

    def __init__(self, seed=None):
        self.value = NORMAL_KPA
        self.random = random.Random(seed)

    def next_value(self):
        self.value += self.random.uniform(-2, 2)
        self.value += (NORMAL_KPA - self.value) * 0.05  # drift back toward normal
        return round(self.value)


def next_delay(rng):
    """Seconds until a tire's next reading: usually 2-6 s, sometimes 8-12 s late."""
    if rng.random() < LATE_CHANCE:
        return rng.uniform(8, 12)
    return rng.uniform(2, 6)


def parse_car(text):
    """'sdv2:55655' -> ('sdv2', 55655)."""
    name, _, port = text.rpartition(":")
    if not name or not port.isdigit():
        raise argparse.ArgumentTypeError(f"expected NAME:PORT, got {text!r}")
    return name, int(port)


def send_together(cars):
    """All four tires of each vehicle in one write, once a second."""
    while True:
        for name, client, tires in cars:
            values = {tire: mock.next_value() for tire, mock in tires.items()}
            client.set_current_values(
                {SIGNALS[tire]: Datapoint(value) for tire, value in values.items()})
            print(f"{name} tire pressure (kPa): {values}", flush=True)
        time.sleep(1)


def send_separately(cars, rng):
    """Every tire of every vehicle on its own schedule, so readings arrive one at a time or late."""
    now = time.monotonic()
    due = {(i, tire): now + next_delay(rng) for i, (_, _, tires) in enumerate(cars) for tire in tires}
    while True:
        i, tire = min(due, key=due.get)
        time.sleep(max(0.0, due[(i, tire)] - time.monotonic()))
        name, client, tires = cars[i]
        value = tires[tire].next_value()
        client.set_current_values({SIGNALS[tire]: Datapoint(value)})
        print(f"{name} {tire}: {value} kPa", flush=True)
        due[(i, tire)] = time.monotonic() + next_delay(rng)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555, help="Kuksa port for a single vehicle")
    parser.add_argument("--car", type=parse_car, action="append", metavar="NAME:PORT",
                        help="a vehicle's label and Kuksa port; repeat for each vehicle")
    parser.add_argument("--together", action="store_true",
                        help="send all four tires at once every second")
    args = parser.parse_args()

    targets = args.car or [("tires", args.port)]
    mocks = {name: {tire: TirePressureMock() for tire in SIGNALS} for name, _ in targets}
    rng = random.Random()

    while True:
        try:
            with ExitStack() as stack:
                cars = []
                for name, port in targets:
                    client = stack.enter_context(VSSClient(args.host, port))
                    print(f"{name}: connected to Kuksa at {args.host}:{port}", flush=True)
                    cars.append((name, client, mocks[name]))
                if args.together:
                    send_together(cars)
                else:
                    send_separately(cars, rng)
        except KeyboardInterrupt:
            break
        except Exception as error:
            print(f"Can't reach Kuksa ({error}), retrying in 3 seconds", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
