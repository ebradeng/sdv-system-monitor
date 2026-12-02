#!/usr/bin/env python3
"""Start the Leda quickstart and send data through it, in one command.

    python run_pipeline.py            # generic signal to the local receiver, no API key needed
    python run_pipeline.py --tires    # tire pressure instead, each tire sent on its own
    python run_pipeline.py --cloud    # Cloud Run, needs secrets/cloud_api_key
    python run_pipeline.py --stop     # shut Leda down

It builds the image archives if they're missing, starts Leda with Docker
Compose, waits for the bootstrap, then runs the feeder and prints what comes
out the other end. Ctrl+C stops the feeder and leaves Leda running.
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
CONTAINER = "leda_1"
LOCAL_URL = "http://10.0.2.2:18080"
CLOUD_URL = "https://sdv-http-receiver-418057313473.northamerica-northeast2.run.app"
DEFAULT_SIGNAL = "Vehicle.Exterior.AirTemperature"
PLACEHOLDER_KEY = "local-test"
BOOT_TIMEOUT = 45 * 60  # x86 Leda is emulated on Apple silicon and can take ~15-20 min
IMAGES = {
    "zenoh-1.10.1.tar": "eclipse/zenoh:1.10.1",
    "sdv-telemetry-tire-v1.tar": "sdv-telemetry:tire-v1",
}
# Files baked into the telemetry image; if any is newer than the archive, rebuild it.
TELEMETRY_SOURCES = ["Dockerfile.telemetry", "requirements.txt", "mock_tire_pressure.py",
                     "zenoh_connector.py", "zenoh_to_cloud.py", "generic_signal.py"]


def say(msg):
    print(f"[run] {msg}", flush=True)


def run(cmd, check=True, capture=False, env=None):
    return subprocess.run(cmd, cwd=HERE, check=check, text=True, env=env,
                          capture_output=capture)


def docker_ok():
    try:
        return run(["docker", "info"], check=False, capture=True).returncode == 0
    except FileNotFoundError:
        return False


def container_state():
    r = run(["docker", "inspect", "-f", "{{.State.Running}}", CONTAINER],
            check=False, capture=True)
    return r.stdout.strip() if r.returncode == 0 else None


def in_leda(cmd):
    """Run a command in the outer container; returns True if it exits 0."""
    return run(["docker", "exec", CONTAINER, "sh", "-c", cmd],
               check=False, capture=True).returncode == 0


def port_free(port):
    with socket.socket() as s:
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def pick_port(wanted):
    """Keep the port of a running Leda, else the wanted one, else a free one nearby."""
    if container_state() == "true":
        r = run(["docker", "port", CONTAINER, "30555/tcp"], check=False, capture=True)
        if r.returncode == 0 and r.stdout.strip():
            return int(r.stdout.split()[0].rsplit(":", 1)[1])
    if port_free(wanted):
        return wanted
    for port in range(wanted + 2, wanted + 50):
        if port_free(port):
            say(f"Port {wanted} is busy, using {port} for Kuksa instead")
            return port
    sys.exit(f"No free port near {wanted}; pass --kuksa-port")


def check_python_deps():
    try:
        import kuksa_client  # noqa: F401
    except ImportError:
        sys.exit("kuksa-client isn't installed for this Python. Run:\n"
                 f"  {sys.executable} -m pip install -r requirements.txt")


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


def start_leda(url, port, signal):
    env = dict(os.environ, SDV_HTTP_URL=url, KUKSA_HOST_PORT=str(port), SDV_SIGNAL=signal)
    # Compose recreates the container (a fresh Leda) if any of these changed.
    run(["docker", "compose", "up", "-d"], env=env)


def wait_for_bootstrap():
    say("Waiting for Leda to boot and the bootstrap to finish "
        "(a few minutes on x86, ~15-20 min emulated on a Mac)")
    start = time.time()
    last = 0
    while True:
        if container_state() != "true":
            sys.exit("Leda container stopped. See: docker compose logs leda_car_1")
        if in_leda("test -f /tmp/sdv-bootstrap-error"):
            run(["docker", "logs", "--tail", "25", CONTAINER], check=False)
            sys.exit("Leda bootstrap failed (log above)")
        if in_leda("test -f /tmp/sdv-bootstrap-ready"):
            say(f"Leda is ready after {int(time.time() - start)} s")
            return
        elapsed = time.time() - start
        if elapsed > BOOT_TIMEOUT:
            sys.exit("Gave up waiting for Leda. See: docker compose logs leda_car_1")
        if elapsed - last >= 60:
            say(f"still booting... {int(elapsed // 60)} min")
            last = elapsed
        time.sleep(10)


def follow_local(stop):
    """Print what the local receiver gets."""
    p = subprocess.Popen(["docker", "logs", "-f", "--since", "1s", CONTAINER],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        if stop.is_set():
            break
        if "Local telemetry" in line:
            print(f"  received  {line.strip()}", flush=True)
    p.terminate()


def follow_cloud(stop):
    """Print the HTTP bridge's results (kanto-cm logs has no follow mode, so poll)."""
    seen = set()
    cmd = ["docker", "exec", CONTAINER, "ssh", "-o", "StrictHostKeyChecking=no",
           "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-p", "2222",
           "root@127.0.0.1", "kanto-cm logs --tail 10 --name sdv-http-bridge"]
    first = True
    while not stop.is_set():
        r = subprocess.run(cmd, capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line not in seen:
                seen.add(line)
                if not first:
                    print(f"  bridge    {line.strip()}", flush=True)
        first = False
        stop.wait(3)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cloud", action="store_true", help="send to Cloud Run instead of the local receiver")
    ap.add_argument("--stop", action="store_true", help="shut Leda down and exit")
    ap.add_argument("--tires", action="store_true",
                    help="run the tire pressure mock (each tire sent on its own) instead of the generic signal")
    ap.add_argument("--signal", default=DEFAULT_SIGNAL, help="VSS signal to carry")
    ap.add_argument("--kuksa-port", type=int, default=55555, help="host port for Kuksa")
    args = ap.parse_args()

    if not docker_ok():
        sys.exit("Docker isn't running. Start Docker Desktop and try again.")
    if args.stop:
        run(["docker", "compose", "down"])
        return

    check_python_deps()
    check_key(args.cloud)
    build_images()
    port = pick_port(args.kuksa_port)
    url = CLOUD_URL if args.cloud else LOCAL_URL
    data = "tire pressure" if args.tires else f"signal {args.signal}"
    say(f"Mode: {'Cloud Run' if args.cloud else 'local receiver'}, {data}, Kuksa on port {port}")
    start_leda(url, port, args.signal)
    wait_for_bootstrap()

    stop = threading.Event()
    watcher = threading.Thread(target=follow_cloud if args.cloud else follow_local,
                               args=(stop,), daemon=True)
    watcher.start()
    say("Feeding values. Ctrl+C to stop (Leda keeps running; --stop shuts it down)")
    if args.tires:
        cmd = [sys.executable, "mock_tire_pressure.py", "--port", str(port)]
    else:
        cmd = [sys.executable, "generic_signal.py", "feed", "--port", str(port), "--signal", args.signal]
    feeder = subprocess.Popen(cmd, cwd=HERE)
    try:
        feeder.wait()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        feeder.terminate()
        say("Stopped the feeder. Leda is still running; `python run_pipeline.py --stop` shuts it down.")


if __name__ == "__main__":
    main()
