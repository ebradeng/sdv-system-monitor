"""Mock tire pressure sensor.

Sends fake tire pressure readings to the Kuksa Databroker. Each tire is sent
on its own at a random moment (about every 0.5-2 s), and now and then a tire
is late by a few seconds, like a real sensor that drops a reading.

Usage:  python mock_tire_pressure.py --port 30555
        python mock_tire_pressure.py --port 30555 --together   # all four once a second
"""
import argparse
import random
import time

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
    """Seconds until a tire's next reading: usually 0.5-2 s, sometimes 3-6 s late."""
    if rng.random() < LATE_CHANCE:
        return rng.uniform(3, 6)
    return rng.uniform(0.5, 2)


def send_together(client, tires):
    """Old behaviour: all four tires in one write, once a second."""
    while True:
        values = {name: tire.next_value() for name, tire in tires.items()}
        client.set_current_values(
            {SIGNALS[name]: Datapoint(value) for name, value in values.items()})
        print("Tire pressure (kPa):", values, flush=True)
        time.sleep(1)


def send_separately(client, tires, rng):
    """Each tire on its own schedule, so readings arrive one at a time or late."""
    now = time.monotonic()
    due = {name: now + next_delay(rng) for name in tires}
    while True:
        name = min(due, key=due.get)
        time.sleep(max(0.0, due[name] - time.monotonic()))
        value = tires[name].next_value()
        client.set_current_values({SIGNALS[name]: Datapoint(value)})
        print(f"{name}: {value} kPa", flush=True)
        due[name] = time.monotonic() + next_delay(rng)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555)
    parser.add_argument("--together", action="store_true",
                        help="send all four tires at once every second")
    args = parser.parse_args()

    tires = {name: TirePressureMock() for name in SIGNALS}
    rng = random.Random()

    while True:
        try:
            with VSSClient(args.host, args.port) as client:
                print(f"Connected to Kuksa at {args.host}:{args.port}")
                if args.together:
                    send_together(client, tires)
                else:
                    send_separately(client, tires, rng)
        except KeyboardInterrupt:
            break
        except Exception as error:
            print(f"Can't reach Kuksa ({error}), retrying in 3 seconds")
            time.sleep(3)


if __name__ == "__main__":
    main()
