"""Send simulated EV sensor readings to the KUKSA Databroker.

Run on Windows: python mock_vehicle_sensors.py --port 55555

Each signal is written separately, once per second. KUKSA forwards
updates to the Zenoh connector running inside Leda.
"""

import argparse
import json
import random
import time

from kuksa_client.grpc import Datapoint, VSSClient

# Keep the same tire signal paths used by the working quickstart.
SIGNALS = {
    "front left": "Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure",
    "front right": "Vehicle.Chassis.Axle.Row1.Wheel.Right.Tire.Pressure",
    "rear left": "Vehicle.Chassis.Axle.Row2.Wheel.Left.Tire.Pressure",
    "rear right": "Vehicle.Chassis.Axle.Row2.Wheel.Right.Tire.Pressure",
}

# Name: (KUKSA VSS path, starting value, noise, decrease per cycle,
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

NORMAL_KPA = 230


class TirePressureMock:
    def __init__(self):
        self.value = NORMAL_KPA

    def next_value(self):
        self.value += random.uniform(-2, 2)
        self.value += (NORMAL_KPA - self.value) * 0.05
        return round(self.value)


class SensorMock:
    def __init__(self, start, variation, decrease, minimum, maximum, decimals):
        self.start = start
        self.value = start
        self.variation = variation
        self.decrease = decrease
        self.minimum = minimum
        self.maximum = maximum
        self.decimals = decimals

    def next_value(self):
        self.value += random.uniform(-self.variation, self.variation)
        self.value -= self.decrease
        if not self.decrease:
            self.value += (self.start - self.value) * 0.05
        self.value = max(self.minimum, min(self.maximum, self.value))
        return round(self.value, self.decimals) if self.decimals else round(self.value)


def unsupported_signal(error):
    message = str(error).lower()
    return any(text in message for text in (
        "not found", "not_found", "not registered", "unknown path", "invalid path",
        "unknown signal", "not available", "does not exist",
    ))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55555)
    args = parser.parse_args()

    tires = {name: TirePressureMock() for name in SIGNALS}
    sensors = {name: SensorMock(*settings[1:]) for name, settings in EXTRA_SIGNALS.items()}
    unsupported = set()

    while True:
        try:
            with VSSClient(args.host, args.port) as client:
                print(f"Connected to Kuksa at {args.host}:{args.port}", flush=True)
                while True:
                    sent = {}
                    for name, tire in tires.items():
                        value = tire.next_value()
                        client.set_current_values({SIGNALS[name]: Datapoint(value)})
                        sent[name.replace(" ", "_") + "_tire_kpa"] = value

                    for name, sensor in sensors.items():
                        if name in unsupported:
                            continue
                        value = sensor.next_value()
                        path = EXTRA_SIGNALS[name][0]
                        try:
                            client.set_current_values({path: Datapoint(value)})
                            sent[name] = value
                        except Exception as error:
                            if not unsupported_signal(error):
                                raise
                            unsupported.add(name)
                            print(f"KUKSA does not support {name}: {path}", flush=True)

                    print(f"Sent {len(sent)}/{len(SIGNALS) + len(EXTRA_SIGNALS)} signals: {json.dumps(sent)}", flush=True)
                    time.sleep(1)
        except KeyboardInterrupt:
            print("Sensor mock stopped.")
            break
        except Exception as error:
            print(f"KUKSA write failed ({error}); retrying in 3 seconds", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
