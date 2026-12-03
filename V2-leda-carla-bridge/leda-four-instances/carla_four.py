"""Spawn four CARLA cars and send their readings to the Windows bridge."""

import json
import logging
import math
import random
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import carla

BRIDGE_URL = "http://127.0.0.1:18081/updates"
SEND_INTERVAL_S = 1.0
LOG = logging.getLogger("carla-four")


def readings(vehicle, carla_map):
    velocity = vehicle.get_velocity()
    speed = math.sqrt(velocity.x ** 2 + velocity.y ** 2 + velocity.z ** 2) * 3.6
    geo = carla_map.transform_to_geolocation(vehicle.get_location())
    return {
        "Vehicle.Speed": float(speed),
        "Vehicle.CurrentLocation.Latitude": float(geo.latitude),
        "Vehicle.CurrentLocation.Longitude": float(geo.longitude),
    }


def send(vehicle_id, signals):
    try:
        body = json.dumps({"vehicleId": vehicle_id, "signals": signals}, allow_nan=False).encode("utf-8")
        request = urllib.request.Request(
            BRIDGE_URL, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(request, timeout=3):
            pass
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError) as error:
        LOG.warning("Dropped vehicle %s update: %s", vehicle_id, error)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = carla.Client("127.0.0.1", 2000)
    client.set_timeout(10.0)
    world = client.get_world()
    carla_map = world.get_map()
    blueprints = [
        blueprint for blueprint in world.get_blueprint_library().filter("vehicle.*")
        if blueprint.has_attribute("base_type") and blueprint.get_attribute("base_type") == "car"
    ]
    if not blueprints:
        raise RuntimeError("No car blueprints are available on this map.")
    spawn_points = carla_map.get_spawn_points()
    random.shuffle(spawn_points)
    vehicles = {}
    pending = {}
    pool = ThreadPoolExecutor(max_workers=4)
    try:
        traffic_manager = client.get_trafficmanager(8000)
        for spawn_point in spawn_points:
            vehicle = world.try_spawn_actor(random.choice(blueprints), spawn_point)
            if vehicle is None:
                continue
            vehicle_id = str(len(vehicles) + 1)
            vehicles[vehicle_id] = vehicle
            vehicle.set_autopilot(True, traffic_manager.get_port())
            traffic_manager.vehicle_percentage_speed_difference(vehicle, 30.0)
            LOG.info("Vehicle %s: %s spawned at %s", vehicle_id, vehicle.type_id, spawn_point.location)
            if len(vehicles) == 4:
                break
        if len(vehicles) != 4:
            raise RuntimeError(f"Could only spawn {len(vehicles)} of four cars.")

        last_send = 0.0
        while True:
            world.wait_for_tick()
            now = time.monotonic()
            if now - last_send < SEND_INTERVAL_S:
                continue
            last_send = now
            for vehicle_id, vehicle in vehicles.items():
                previous = pending.get(vehicle_id)
                if previous is not None:
                    if not previous.done():
                        LOG.warning("Dropped vehicle %s update: previous send still in progress", vehicle_id)
                        continue
                    previous.result()
                pending[vehicle_id] = pool.submit(send, vehicle_id, readings(vehicle, carla_map))
    except KeyboardInterrupt:
        LOG.info("Stopping CARLA cars")
    finally:
        try:
            pool.shutdown(wait=True, cancel_futures=True)
            for future in pending.values():
                if not future.cancelled():
                    future.result()
        finally:
            for vehicle_id, vehicle in vehicles.items():
                try:
                    if not vehicle.destroy():
                        LOG.error("Failed to destroy vehicle %s", vehicle_id)
                except RuntimeError:
                    LOG.exception("Failed to destroy vehicle %s", vehicle_id)


if __name__ == "__main__":
    main()
