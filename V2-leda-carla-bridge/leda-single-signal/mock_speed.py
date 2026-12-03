"""Write simulated Vehicle.Speed values to a Leda Kuksa Databroker."""

import argparse
import time

from kuksa_client.grpc import Datapoint, VSSClient


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55556)
    args = parser.parse_args()

    with VSSClient(args.host, args.port) as client:
        speed = 30.0
        while True:
            client.set_current_values({"Vehicle.Speed": Datapoint(speed)})
            print(f"Vehicle.Speed: {speed}", flush=True)
            speed = 30.0 if speed >= 40.0 else speed + 1.0
            time.sleep(1)


if __name__ == "__main__":
    main()
