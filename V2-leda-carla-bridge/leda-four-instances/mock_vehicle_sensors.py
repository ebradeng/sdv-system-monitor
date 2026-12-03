"""Mock vehicle sensors: tire pressure plus the EV sensors from Ethan's mock.

Sends fake readings to the Kuksa Databroker. Every signal of every vehicle is
sent on its own at a random moment (about every 2-6 s, like a real sensor),
and now and then a reading is late (8-12 s), like a sensor that drops one.

Signals (VSS paths and value ranges match leda-quickstart/mock_vehicle_sensors.py
on the feature/splunk-dashboard branch, so every vehicle looks the same in Splunk):
  - the four tire pressures (kPa)
  - battery charge (%), cabin temperature (C), front-left brake fluid (%),
    washer fluid (%)

One run can feed several vehicles: each vehicle is its own Leda with its own
Kuksa, so give one --car NAME:PORT per vehicle. The vehicle ID itself is added
later by the connector in that vehicle's Leda; NAME is only a printout label.
If a vehicle's Kuksa doesn't know a signal path, that signal is skipped for
that vehicle and the rest keep going.

Usage:  python mock_vehicle_sensors.py --port 30555
        python mock_vehicle_sensors.py --car "vehicle 3:55555" --car "vehicle 4:55655"
        python mock_vehicle_sensors.py --port 30555 --together   # every signal once a second
"""
import argparse
import random
import time
from contextlib import ExitStack

from kuksa_client.grpc import Datapoint, VSSClient

# Same tire signal paths as the quickstart.
SIGNALS = {
    "front left": "Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure",
    "front right": "Vehicle.Chassis.Axle.Row1.Wheel.Right.Tire.Pressure",
    "rear left": "Vehicle.Chassis.Axle.Row2.Wheel.Left.Tire.Pressure",
    "rear right": "Vehicle.Chassis.Axle.Row2.Wheel.Right.Tire.Pressure",
}

# Name: (Kuksa VSS path, starting value, noise, decrease per reading,
#        minimum, maximum, decimal places)
EXTRA_SIGNALS = {
    "battery_charge_pct": (
        "Vehicle.Powertrain.TractionBattery.StateOfCharge.Displayed",
        85.0, 0.0, 0.03, 0, 100, 1,
    ),
    "cabin_temp_c": (
        "Vehicle.Cabin.HVAC.AmbientAirTemperature",
        22.0, 0.1, 0.0, 16, 30, 1,
    ),
    "brake_fluid_front_left_pct": (
        "Vehicle.Chassis.Axle.Row1.Wheel.Left.Brake.FluidLevel",
        94, 0.0, 0.0, 0, 100, 0,
    ),
    "washer_fluid_pct": (
        "Vehicle.Body.Windshield.Front.WasherFluid.Level",
        76, 0.0, 0.01, 0, 100, 0,
    ),
}

NORMAL_KPA = 230  # normal car tire pressure
LATE_CHANCE = 0.1  # how often a reading comes late


class TirePressureMock:
    """Produces tire pressure values that drift a little around NORMAL_KPA."""

    def __init__(self, seed=None):
        self.value = NORMAL_KPA
        self.random = random.Random(seed)

    def next_value(self):
        self.value += self.random.uniform(-2, 2)
        self.value += (NORMAL_KPA - self.value) * 0.05  # drift back toward normal
        return round(self.value)


class SensorMock:
    """One EV sensor: noise around a start value, or a slow steady decrease, kept in range."""

    def __init__(self, start, variation, decrease, minimum, maximum, decimals, seed=None):
        self.start = start
        self.value = start
        self.variation = variation
        self.decrease = decrease
        self.minimum = minimum
        self.maximum = maximum
        self.decimals = decimals
        self.random = random.Random(seed)

    def next_value(self):
        self.value += self.random.uniform(-self.variation, self.variation)
        self.value -= self.decrease
        if not self.decrease:
            self.value += (self.start - self.value) * 0.05  # drift back toward start
        self.value = max(self.minimum, min(self.maximum, self.value))
        return round(self.value, self.decimals) if self.decimals else round(self.value)


def vehicle_signals():
    """{name: (vss_path, mock)} for every signal of one vehicle."""
    signals = {name: (path, TirePressureMock()) for name, path in SIGNALS.items()}
    for name, (path, *settings) in EXTRA_SIGNALS.items():
        signals[name] = (path, SensorMock(*settings))
    return signals


def next_delay(rng):
    """Seconds until a signal's next reading: usually 2-6 s, sometimes 8-12 s late."""
    if rng.random() < LATE_CHANCE:
        return rng.uniform(8, 12)
    return rng.uniform(2, 6)


def unsupported_signal(error):
    """True if Kuksa rejected a write because it doesn't know the signal path."""
    message = str(error).lower()
    return any(text in message for text in (
        "not found", "not_found", "not registered", "unknown path", "invalid path",
        "unknown signal", "not available", "does not exist",
    ))


def parse_car(text):
    """'vehicle 4:55655' -> ('vehicle 4', 55655)."""
    name, _, port = text.rpartition(":")
    if not name or not port.isdigit():
        raise argparse.ArgumentTypeError(f"expected NAME:PORT, got {text!r}")
    return name, int(port)


def write(car, name):
    """Send the next value of one signal; drop the signal if Kuksa doesn't know its path."""
    label, client, signals = car
    path, mock = signals[name]
    value = mock.next_value()
    try:
        client.set_current_values({path: Datapoint(value)})
    except Exception as error:
        if not unsupported_signal(error):
            raise
        del signals[name]
        print(f"{label}: Kuksa does not support {name} ({path}); skipping it", flush=True)
        return
    print(f"{label} {name}: {value}", flush=True)


def send_together(cars):
    """Every signal of each vehicle, once a second."""
    while True:
        for car in cars:
            for name in list(car[2]):
                write(car, name)
        time.sleep(1)


def send_separately(cars, rng):
    """Every signal of every vehicle on its own schedule, so readings arrive one at a time or late."""
    now = time.monotonic()
    due = {(i, name): now + next_delay(rng) for i, car in enumerate(cars) for name in car[2]}
    while due:
        i, name = min(due, key=due.get)
        time.sleep(max(0.0, due[(i, name)] - time.monotonic()))
        if name in cars[i][2]:
            write(cars[i], name)
        if name in cars[i][2]:
            due[(i, name)] = time.monotonic() + next_delay(rng)
        else:  # dropped as unsupported
            del due[(i, name)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555, help="Kuksa port for a single vehicle")
    parser.add_argument("--car", type=parse_car, action="append", metavar="NAME:PORT",
                        help="a vehicle's label and Kuksa port; repeat for each vehicle")
    parser.add_argument("--together", action="store_true",
                        help="send every signal at once every second")
    args = parser.parse_args()

    targets = args.car or [("vehicle", args.port)]
    signals = {label: vehicle_signals() for label, _ in targets}
    rng = random.Random()

    while True:
        try:
            with ExitStack() as stack:
                cars = []
                for label, port in targets:
                    client = stack.enter_context(VSSClient(args.host, port))
                    print(f"{label}: connected to Kuksa at {args.host}:{port}", flush=True)
                    cars.append((label, client, signals[label]))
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
