"""Route local CARLA updates to the matching healthy Leda Databroker."""

import json
import logging
import math
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from kuksa_client.grpc import Datapoint, VSSClient, VSSClientError

LOG = logging.getLogger("vehicle-bridge")
VEHICLES = ("1", "2", "3", "4")
RECONNECT_INTERVAL = 2
RPC_TIMEOUT = 1


def configured_ports():
    ports = {vehicle_id: int(os.environ.get(f"KUKSA_PORT_{vehicle_id}", 15555 + int(vehicle_id)))
             for vehicle_id in VEHICLES}
    if any(not 1 <= port <= 65535 for port in ports.values()) or len(set(ports.values())) != 4:
        raise ValueError("Kuksa ports must be four distinct TCP ports from 1 to 65535")
    return ports


def validate_update(payload):
    if not isinstance(payload, dict) or set(payload) != {"vehicleId", "signals"}:
        raise ValueError("expected vehicleId and signals")
    vehicle_id = payload["vehicleId"]
    if not isinstance(vehicle_id, str) or vehicle_id not in VEHICLES:
        raise ValueError("unknown vehicle ID")
    signals = payload["signals"]
    if not isinstance(signals, dict) or not signals:
        raise ValueError("signals must be a non-empty object")
    for path, value in signals.items():
        if not isinstance(path, str) or not path.startswith("Vehicle.") or len(path) <= len("Vehicle."):
            raise ValueError("invalid signal path")
        if not isinstance(value, (bool, int, float, str)) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            raise ValueError(f"invalid value for {path}")
    return vehicle_id, signals


def docker_healthy(vehicle_id):
    result = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Health.Status}}", f"leda_four_{vehicle_id}"],
        capture_output=True, text=True, timeout=3, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "docker inspect failed")
    return result.stdout.strip() == "healthy"


def probe_kuksa(port):
    with VSSClient("127.0.0.1", port, ensure_startup_connection=False) as client:
        if client.get_server_info(timeout=RPC_TIMEOUT) is None:
            raise RuntimeError("Kuksa did not return server information")


class Vehicle:
    def __init__(self, vehicle_id, port):
        self.vehicle_id = vehicle_id
        self.port = port
        self.ready = False
        self.reason = None
        self.write_lock = threading.Lock()

    def set_status(self, ready, reason):
        if (self.ready, self.reason) != (ready, reason):
            LOG.info("Vehicle %s %s: %s", self.vehicle_id,
                     "ready" if ready else "unavailable", reason)
        self.ready = ready
        self.reason = reason

    def check(self):
        try:
            if not docker_healthy(self.vehicle_id):
                self.set_status(False, "Docker health is not healthy")
                return
            probe_kuksa(self.port)
            self.set_status(True, f"Kuksa connected on {self.port}")
        except (OSError, subprocess.SubprocessError, RuntimeError, VSSClientError) as error:
            self.set_status(False, str(error))

    def write(self, signals):
        if not self.ready:
            LOG.warning("Dropped vehicle %s update: instance unavailable", self.vehicle_id)
            return False
        if not self.write_lock.acquire(blocking=False):
            LOG.warning("Dropped vehicle %s update: previous write still in progress", self.vehicle_id)
            return False
        try:
            if not self.ready:
                LOG.warning("Dropped vehicle %s update: instance unavailable", self.vehicle_id)
                return False
            with VSSClient("127.0.0.1", self.port, ensure_startup_connection=False) as client:
                client.set_current_values(
                    {path: Datapoint(value) for path, value in signals.items()},
                    timeout=RPC_TIMEOUT,
                )
            return True
        except (OSError, ValueError, TypeError, OverflowError, VSSClientError) as error:
            LOG.warning("Dropped vehicle %s update: %s", self.vehicle_id, error)
            self.set_status(False, f"write failed: {error}")
            return False
        finally:
            self.write_lock.release()

    def monitor(self, stop):
        while not stop.is_set():
            self.check()
            stop.wait(RECONNECT_INTERVAL)


class Router:
    def __init__(self, ports):
        self.vehicles = {vehicle_id: Vehicle(vehicle_id, port) for vehicle_id, port in ports.items()}
        self.stop = threading.Event()

    def start(self):
        for vehicle in self.vehicles.values():
            threading.Thread(target=vehicle.monitor, args=(self.stop,), daemon=True).start()

    def route(self, payload):
        vehicle_id, signals = validate_update(payload)
        return self.vehicles[vehicle_id].write(signals)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/updates":
            self.send_error(404)
            return
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 65536:
                raise ValueError("invalid content length")
            payload = json.loads(self.rfile.read(length))
            delivered = self.server.router.route(payload)
        except (KeyError, ValueError, UnicodeDecodeError) as error:
            LOG.warning("Dropped invalid update: %s", error)
            self.send_error(400, str(error))
            return
        self.send_response(200 if delivered else 503)
        self.end_headers()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("kuksa_client.grpc").setLevel(logging.WARNING)
    router = Router(configured_ports())
    router.start()
    server = ThreadingHTTPServer(("127.0.0.1", 18081), Handler)
    server.router = router
    LOG.info("Bridge listening on http://127.0.0.1:18081/updates")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("Stopping bridge")
    finally:
        router.stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
