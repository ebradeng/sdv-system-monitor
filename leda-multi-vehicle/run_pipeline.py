#!/usr/bin/env python3
"""Start the Leda vehicles and send data through them, in one command.

    python run_pipeline.py --sensors               # 2 Leda vehicles: tires + EV sensors, local receiver
    python run_pipeline.py --sensors --vehicles 1  # only vehicle 3
    python run_pipeline.py --sensors --cloud       # Cloud Run, needs secrets/cloud_api_key
    python run_pipeline.py                         # the single generic signal instead
(--tires is the same as --sensors.)
    python run_pipeline.py --stop                # shut every vehicle down

Each vehicle is its own Eclipse Leda (leda_1 and leda_2, vehicle IDs "3" and
"4"). The script builds the image archives if they're missing or the code
changed, starts the vehicles with Docker Compose, waits for every bootstrap,
then runs one mock sensor that feeds every vehicle in turn and prints what
comes out the other end.
Ctrl+C stops the sensors and leaves Leda running.
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_VEHICLES = 2
DEFAULT_PORTS = {1: 55555, 2: 55655}
VEHICLE_IDS = {1: "3", 2: "4"}  # must match VEHICLE_ID in compose.yaml  # host port for each vehicle's Kuksa
LOCAL_URL = "http://10.0.2.2:18080"
CLOUD_URL = "https://sdv-http-receiver-418057313473.northamerica-northeast2.run.app"
DEFAULT_SIGNAL = "Vehicle.Exterior.AirTemperature"
PLACEHOLDER_KEY = "local-test"
BOOT_TIMEOUT = 90 * 60  # x86 Leda is emulated on Apple silicon; several at once boot slower
GB_PER_VEHICLE = 2  # each Leda VM is started with -m 2G
IMAGES = {
    "zenoh-1.10.1.tar": "eclipse/zenoh:1.10.1",
    "sdv-telemetry-tire-v1.tar": "sdv-telemetry:tire-v1",
}
# Files baked into the telemetry image; if any is newer than the archive, rebuild it.
TELEMETRY_SOURCES = ["Dockerfile.telemetry", "requirements.txt", "mock_vehicle_sensors.py",
                     "zenoh_connector.py", "zenoh_to_cloud.py", "generic_signal.py"]
print_lock = threading.Lock()


class Vehicle:
    def __init__(self, n):
        self.n = n
        self.id = VEHICLE_IDS[n]
        self.label = f"vehicle {self.id}"
        self.service = f"leda_car_{n}"
        self.container = f"leda_{n}"
        self.port = DEFAULT_PORTS[n]


def say(msg):
    with print_lock:
        print(f"[run] {msg}", flush=True)


def show(vehicle, msg):
    with print_lock:
        print(f"[{vehicle.label}] {msg}", flush=True)


def run(cmd, check=True, capture=False, env=None):
    return subprocess.run(cmd, cwd=HERE, check=check, text=True, env=env,
                          capture_output=capture)


def docker_ok():
    try:
        return run(["docker", "info"], check=False, capture=True).returncode == 0
    except FileNotFoundError:
        return False


def docker_memory_gb():
    r = run(["docker", "info", "--format", "{{.MemTotal}}"], check=False, capture=True)
    try:
        return int(r.stdout.strip()) / 1024 ** 3
    except ValueError:
        return None


def running(container):
    r = run(["docker", "inspect", "-f", "{{.State.Running}}", container],
            check=False, capture=True)
    return r.returncode == 0 and r.stdout.strip() == "true"


def in_container(container, cmd):
    """Run a command in a vehicle's outer container; returns True if it exits 0."""
    return run(["docker", "exec", container, "sh", "-c", cmd],
               check=False, capture=True).returncode == 0


def port_free(port):
    with socket.socket() as s:
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def pick_ports(vehicles):
    """Keep the port of a running vehicle, else its default, else a free one nearby."""
    taken = set()
    for v in vehicles:
        if running(v.container):
            r = run(["docker", "port", v.container, "30555/tcp"], check=False, capture=True)
            if r.returncode == 0 and r.stdout.strip():
                v.port = int(r.stdout.split()[0].rsplit(":", 1)[1])
                taken.add(v.port)
                continue
        wanted = v.port
        for port in [wanted] + list(range(wanted + 2, wanted + 50)):
            if port not in taken and port_free(port):
                if port != wanted:
                    say(f"Port {wanted} is busy, using {port} for {v.label}'s Kuksa instead")
                v.port = port
                taken.add(port)
                break
        else:
            sys.exit(f"No free port near {wanted} for {v.label}")


def check_python_deps():
    try:
        import kuksa_client  # noqa: F401
    except ImportError:
        sys.exit("kuksa-client isn't installed for this Python. Run:\n"
                 f"  {sys.executable} -m pip install -r requirements.txt")


def check_memory(count):
    mem = docker_memory_gb()
    need = count * GB_PER_VEHICLE + 1
    if mem is not None and mem < need:
        say(f"Warning: {count} vehicles need about {need} GB but Docker has {mem:.1f} GB. "
            "Raise it in Docker Desktop > Settings > Resources > Memory, or use fewer --vehicles.")


def build_images():
    (HERE / "images").mkdir(exist_ok=True)
    for tar, image in IMAGES.items():
        out = HERE / "images" / tar
        if out.exists() and not stale(out, image):
            continue
        say(f"Building {tar}")
        if image.startswith("eclipse/"):
            run(["docker", "pull", "--platform", "linux/amd64", image])
        else:
            run(["docker", "build", "--platform", "linux/amd64",
                 "-f", "Dockerfile.telemetry", "-t", image, "."])
        run(["docker", "image", "save", "--platform", "linux/amd64",
             "--output", str(out), image])


def stale(archive, image):
    """True if the telemetry code changed after its image archive was saved."""
    if image.startswith("eclipse/"):
        return False
    built = archive.stat().st_mtime
    return any((HERE / f).stat().st_mtime > built for f in TELEMETRY_SOURCES)


def check_key(cloud):
    key_file = HERE / "secrets" / "cloud_api_key"
    key = key_file.read_text(encoding="utf-8").strip() if key_file.exists() else ""
    if cloud:
        if not key or key == PLACEHOLDER_KEY:
            sys.exit(f"--cloud needs the real API key in {key_file}\n"
                     "Ask the team for it and paste it into that file (it's gitignored).")
    elif not key:
        key_file.parent.mkdir(exist_ok=True)
        key_file.write_text(PLACEHOLDER_KEY + "\n", encoding="utf-8")
        say("Wrote a placeholder API key for local testing")


def compose_env(vehicles, url, signal):
    env = dict(os.environ, SDV_HTTP_URL=url, SDV_SIGNAL=signal)
    for v in vehicles:
        env[f"KUKSA_PORT_{v.n}"] = str(v.port)
    return env


def start_vehicles(vehicles, url, signal):
    # Compose recreates a container (a fresh Leda) only if its settings changed.
    run(["docker", "compose", "up", "-d"] + [v.service for v in vehicles],
        env=compose_env(vehicles, url, signal))


def in_leda(vehicle, cmd):
    """Run a command inside the vehicle's Leda VM over SSH; returns its output."""
    r = run(["docker", "exec", vehicle.container, "ssh", "-o", "StrictHostKeyChecking=no",
             "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-p", "2222",
             "root@127.0.0.1", cmd], check=False, capture=True)
    return r.stdout


def kuksa_running(vehicle):
    """Leda deploys its own Kuksa databroker; on a fresh VM it can come up after our bootstrap."""
    for line in in_leda(vehicle, "kanto-cm list").splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) > 3 and cols[1] == "databroker":
            return cols[3] == "Running"
    return False


def wait_for_bootstrap(vehicles):
    say(f"Waiting for {len(vehicles)} Leda vehicle(s) to boot and bootstrap "
        "(a few minutes each on x86; emulated on a Mac it's ~15-20 min for one, longer for several)")
    start = time.time()
    last = 0
    pending = list(vehicles)
    while pending:
        for v in list(pending):
            if not running(v.container):
                sys.exit(f"{v.container} stopped (out of memory?). See: docker compose logs {v.service}")
            if in_container(v.container, "test -f /tmp/sdv-bootstrap-error"):
                run(["docker", "logs", "--tail", "25", v.container], check=False)
                sys.exit(f"{v.label}: Leda bootstrap failed (log above)")
            if in_container(v.container, "test -f /tmp/sdv-bootstrap-ready") and kuksa_running(v):
                say(f"{v.label} is ready after {int(time.time() - start)} s")
                pending.remove(v)
        if not pending:
            return
        elapsed = time.time() - start
        if elapsed > BOOT_TIMEOUT:
            sys.exit(f"Gave up waiting for {', '.join(v.label for v in pending)}")
        if elapsed - last >= 60:
            say(f"still booting {', '.join(v.label for v in pending)}... {int(elapsed // 60)} min")
            last = elapsed
        time.sleep(10)


def follow_local(vehicle, stop):
    """Print what this vehicle's local receiver gets."""
    p = subprocess.Popen(["docker", "logs", "-f", "--since", "1s", vehicle.container],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        if stop.is_set():
            break
        if "Local telemetry" in line:
            show(vehicle, f"received  {line.split('Local telemetry:', 1)[1].strip()}")
    p.terminate()


def follow_cloud(vehicle, stop):
    """Print this vehicle's HTTP bridge results (kanto-cm logs has no follow mode, so poll)."""
    seen = set()
    cmd = ["docker", "exec", vehicle.container, "ssh", "-o", "StrictHostKeyChecking=no",
           "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-p", "2222",
           "root@127.0.0.1", "kanto-cm logs --tail 10 --name sdv-http-bridge"]
    first = True
    while not stop.is_set():
        r = subprocess.run(cmd, capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line not in seen:
                seen.add(line)
                if not first:
                    show(vehicle, f"bridge    {line.strip()}")
        first = False
        stop.wait(3)


def start_process(cmd, label):
    p = subprocess.Popen(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def relay():
        for line in p.stdout:
            with print_lock:
                print(f"{label}{line.rstrip()}", flush=True)

    threading.Thread(target=relay, daemon=True).start()
    return p


def start_feeders(vehicles, tires, signal):
    if tires:  # one mock sensor feeds every vehicle in turn
        cmd = [sys.executable, "-u", "mock_vehicle_sensors.py"]
        for v in vehicles:
            cmd += ["--car", f"{v.label}:{v.port}"]
        return [start_process(cmd, "[sensor] ")]
    return [start_process([sys.executable, "-u", "generic_signal.py", "feed",
                           "--port", str(v.port), "--signal", signal], f"[{v.label}] sensor    ")
            for v in vehicles]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vehicles", type=int, default=MAX_VEHICLES, choices=range(1, MAX_VEHICLES + 1),
                    help=f"how many Leda vehicles to run (default {MAX_VEHICLES})")
    ap.add_argument("--sensors", "--tires", dest="tires", action="store_true",
                    help="run the vehicle sensor mock (tires, battery, cabin temperature, brake and "
                         "washer fluid; each reading sent on its own) instead of the generic signal")
    ap.add_argument("--cloud", action="store_true", help="send to Cloud Run instead of the local receiver")
    ap.add_argument("--stop", action="store_true", help="shut every vehicle down and exit")
    ap.add_argument("--signal", default=DEFAULT_SIGNAL, help="VSS signal to carry")
    args = ap.parse_args()

    if not docker_ok():
        sys.exit("Docker isn't running. Start Docker Desktop and try again.")
    if args.stop:
        run(["docker", "compose", "down"])
        return

    vehicles = [Vehicle(n) for n in range(1, args.vehicles + 1)]
    check_python_deps()
    check_key(args.cloud)
    check_memory(len(vehicles))
    build_images()
    pick_ports(vehicles)
    url = CLOUD_URL if args.cloud else LOCAL_URL
    data = "vehicle sensors (tires + EV sensors)" if args.tires else f"signal {args.signal}"
    say(f"Mode: {'Cloud Run' if args.cloud else 'local receiver'}, {data}")
    for v in vehicles:
        say(f"{v.label}: container {v.container}, Kuksa on port {v.port}")
    start_vehicles(vehicles, url, args.signal)
    wait_for_bootstrap(vehicles)

    stop = threading.Event()
    follow = follow_cloud if args.cloud else follow_local
    for v in vehicles:
        threading.Thread(target=follow, args=(v, stop), daemon=True).start()
    say("Feeding values. Ctrl+C to stop (Leda keeps running; --stop shuts it down)")
    feeders = start_feeders(vehicles, args.tires, args.signal)
    try:
        while all(f.poll() is None for f in feeders):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for f in feeders:
            f.terminate()
        say("Stopped the sensors. Leda is still running; `python run_pipeline.py --stop` shuts it down.")


if __name__ == "__main__":
    main()
