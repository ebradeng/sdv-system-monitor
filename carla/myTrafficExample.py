"""Spawn one autopilot car in CARLA and send its speed and position to Kuksa.

Requires: pip install kuksa-client
Kuksa is reached on the leda-single-signal exposed port (host 55556).
"""

import argparse
import logging
import math
import random
import time

import carla
from kuksa_client.grpc import Datapoint, VSSClient

SEND_INTERVAL_S = 1.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kuksa-host", default="127.0.0.1")
    parser.add_argument("--kuksa-port", type=int, default=55556)
    args = parser.parse_args()

    client = carla.Client("127.0.0.1", 2000)
    client.set_timeout(10.0)
    world = client.get_world()
    carla_map = world.get_map()

    cars = [
        blueprint
        for blueprint in world.get_blueprint_library().filter("vehicle.*")
        if blueprint.has_attribute("base_type")
        and blueprint.get_attribute("base_type") == "car"
    ]
    if not cars:
        raise RuntimeError("No car blueprints are available on this map.")

    spawn_points = carla_map.get_spawn_points()
    random.shuffle(spawn_points)

    vehicle = None
    try:
        traffic_manager = client.get_trafficmanager(8000)
        for spawn_point in spawn_points:
            vehicle = world.try_spawn_actor(random.choice(cars), spawn_point)
            if vehicle is not None:
                break
        if vehicle is None:
            raise RuntimeError("Could not spawn a car at any spawn point.")

        vehicle.set_autopilot(True, traffic_manager.get_port())
        traffic_manager.vehicle_percentage_speed_difference(vehicle, 30.0)
        print(f"Vehicle: {vehicle.type_id} spawned at {spawn_point.location}.")
        world.get_spectator().set_transform(carla.Transform(
            spawn_point.location + carla.Location(z=15),
            carla.Rotation(pitch=-90),
        ))

        with VSSClient(args.kuksa_host, args.kuksa_port) as kuksa:
            print(f"Connected to Kuksa at {args.kuksa_host}:{args.kuksa_port}. Press Ctrl+C to stop.")
            last_send = 0.0
            while True:
                world.wait_for_tick()
                now = time.monotonic()
                if now - last_send < SEND_INTERVAL_S:
                    continue
                last_send = now

                velocity = vehicle.get_velocity()
                speed_ms = math.sqrt(velocity.x**2 + velocity.y**2 + velocity.z**2)
                speed_kmh = speed_ms * 3.6  # Vehicle.Speed is km/h

                location = vehicle.get_location()
                # CARLA x/y are metres in the map frame. Latitude/Longitude are
                # bounded degrees, so convert through the map's geo-reference.
                geo = carla_map.transform_to_geolocation(location)

                kuksa.set_current_values({
                    "Vehicle.Speed": Datapoint(float(speed_kmh)),
                    "Vehicle.CurrentLocation.Latitude": Datapoint(float(geo.latitude)),
                    "Vehicle.CurrentLocation.Longitude": Datapoint(float(geo.longitude)),
                })
                print(
                    f"Sent speed={speed_kmh:.2f} km/h "
                    f"x={location.x:.2f} y={location.y:.2f} "
                    f"-> lat={geo.latitude:.6f} lon={geo.longitude:.6f}",
                    flush=True,
                )
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        if vehicle is not None:
            try:
                if not vehicle.destroy():
                    logging.error("Failed to destroy vehicle.")
            except RuntimeError:
                logging.exception("Failed to destroy vehicle.")


if __name__ == "__main__":
    main()