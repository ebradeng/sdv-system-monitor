"""Post every Zenoh Vehicle/** update to an HTTP receiver as one JSON object."""

import json
import math
import os
import signal
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

TARGET_URL = os.environ.get("HTTP_TARGET_URL", "http://10.0.2.2:18080")
API_KEY_FILE = os.environ.get("SDV_API_KEY_FILE")
MAX_PENDING = 1000


def read_api_key(path):
    """Return the stripped API key from a file, or None when no file is set."""
    if not path:
        return None
    with open(path, encoding="utf-8") as key_file:
        key = key_file.read().strip()
    if not key:
        raise ValueError(f"API key file {path} is empty")
    return key


def make_payload(vehicle_id, key, raw):
    """Build the agreed JSON body from a Zenoh key and its JSON payload."""
    if not vehicle_id or not key.startswith("Vehicle/"):
        raise ValueError("A vehicle ID and a Vehicle Zenoh key are required")
    update = json.loads(raw)
    value = update["value"]
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        raise ValueError("Value is missing or not finite")
    timestamp = update["timestamp"]
    if datetime.fromisoformat(timestamp).tzinfo is None:
        raise ValueError("Timestamp has no UTC offset")
    return json.dumps(
        {
            "vehicleId": vehicle_id,
            "signal": key.replace("/", "."),
            "value": value,
            "timestamp": timestamp,
        },
        allow_nan=False,
    ).encode("utf-8")


def forward(vehicle_id, key, raw, url=None, api_key=None):
    url = url or TARGET_URL
    try:
        payload = make_payload(vehicle_id, key, raw)
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["X-API-Key"] = api_key
        request = urllib.request.Request(url, data=payload, headers=headers)
        with urllib.request.urlopen(request, timeout=15) as response:
            print(f"Forwarded {key}: HTTP {response.status}", flush=True)
    except (ValueError, KeyError, TypeError, urllib.error.URLError) as error:
        print(f"Dropped {key}: {error}", flush=True)


def main():
    import zenoh

    vehicle_id = os.environ.get("VEHICLE_ID")
    if not vehicle_id:
        raise SystemExit("VEHICLE_ID is required")
    api_key = read_api_key(API_KEY_FILE)
    config = zenoh.Config()
    config.insert_json5("mode", '"client"')
    config.insert_json5(
        "connect/endpoints", json.dumps([os.environ.get("ZENOH_ENDPOINT", "tcp/127.0.0.1:7447")])
    )
    session = zenoh.open(config)
    pool = ThreadPoolExecutor(max_workers=4)
    pending = threading.Semaphore(MAX_PENDING)

    def done(_):
        pending.release()

    def on_sample(sample):
        if not pending.acquire(blocking=False):
            print(f"Dropped {sample.key_expr}: too many pending updates", flush=True)
            return
        pool.submit(
            forward, vehicle_id, str(sample.key_expr), sample.payload.to_bytes(), TARGET_URL, api_key
        ).add_done_callback(done)

    subscriber = session.declare_subscriber("Vehicle/**", on_sample)
    print(f"Forwarding vehicle {vehicle_id} signals to {TARGET_URL}", flush=True)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        subscriber.undeclare()
        session.close()
        pool.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
