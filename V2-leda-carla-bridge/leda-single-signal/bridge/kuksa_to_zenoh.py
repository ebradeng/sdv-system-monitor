"""Forward every Kuksa sensor/actuator update to Zenoh, one key per signal.

This is read-only toward Kuksa: nothing received from Zenoh is written back.
Each Zenoh key is the VSS path with "." replaced by "/" and the payload is
{"value": ..., "timestamp": "<ISO 8601 UTC>"}. The timestamp is the one the
Databroker stored with the update.
"""

import json
import os
import signal
import threading

DISCOVERY_INTERVAL = float(os.environ.get("DISCOVERY_INTERVAL", "30"))
RETRY_DELAY = 5
# Entry type 1 is an attribute: static, so it never produces updates.
ATTRIBUTE = 1
# Forward every signal by default; Leda's built-in feeders are stopped at
# bootstrap so only signals written by your own scripts appear. Set a
# comma-separated KUKSA_SIGNAL_ALLOWLIST to restrict the pipeline to specific paths.
DEFAULT_ALLOWLIST = "*"


def parse_allowlist(value):
    """Return the set of allowed paths, or None to allow every signal."""
    paths = {item.strip() for item in value.split(",") if item.strip()}
    return None if "*" in paths else paths


def encode_update(datapoint):
    """Return the Zenoh payload for a datapoint, or None if it cannot be sent."""
    if datapoint is None or datapoint.value is None or datapoint.timestamp is None:
        return None
    try:
        return json.dumps(
            {"value": datapoint.value, "timestamp": datapoint.timestamp.isoformat()},
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        return None


class Forwarder:
    def __init__(self, host, port, publish, allowlist=None):
        self.host = host
        self.port = port
        self.publish = publish
        self.allowlist = allowlist
        self.subscribed = set()
        self.lock = threading.Lock()
        self.stop = threading.Event()

    def discover(self, client):
        metadata = client.get_metadata(["Vehicle.**"])
        return {
            path
            for path, entry in metadata.items()
            if int(entry.entry_type) != ATTRIBUTE
            and (self.allowlist is None or path in self.allowlist)
        }

    def run_subscription(self, paths):
        from kuksa_client.grpc import VSSClient

        try:
            with VSSClient(self.host, self.port) as client:
                # The broker replays stored values on subscribe; remember their
                # timestamps so only genuinely new updates are forwarded.
                baseline = {
                    path: dp.timestamp
                    for path, dp in client.get_current_values(sorted(paths)).items()
                    if dp is not None
                }
                for updates in client.subscribe_current_values(sorted(paths)):
                    for path, datapoint in updates.items():
                        # No value yet, or the replayed stored value.
                        if datapoint is None or datapoint.value is None:
                            continue
                        if baseline.get(path) == datapoint.timestamp:
                            continue
                        baseline.pop(path, None)
                        payload = encode_update(datapoint)
                        if payload is None:
                            print(f"Dropped unsendable update for {path}", flush=True)
                            continue
                        self.publish(path.replace(".", "/"), payload)
        except Exception as error:
            print(f"Kuksa subscription ended ({len(paths)} signals): {error}", flush=True)
        finally:
            with self.lock:
                self.subscribed -= paths

    def run(self):
        from kuksa_client.grpc import VSSClient

        while not self.stop.is_set():
            try:
                with VSSClient(self.host, self.port) as client:
                    print(f"Connected to Kuksa at {self.host}:{self.port}", flush=True)
                    while not self.stop.is_set():
                        with self.lock:
                            new = self.discover(client) - self.subscribed
                            self.subscribed |= new
                        if new:
                            print(f"Subscribing to {len(new)} new signals", flush=True)
                            threading.Thread(
                                target=self.run_subscription, args=(new,), daemon=True
                            ).start()
                        self.stop.wait(DISCOVERY_INTERVAL)
            except Exception as error:
                print(f"Kuksa unavailable: {error}", flush=True)
                self.stop.wait(RETRY_DELAY)


def main():
    import zenoh

    config = zenoh.Config()
    config.insert_json5("mode", '"client"')
    config.insert_json5(
        "connect/endpoints", json.dumps([os.environ.get("ZENOH_ENDPOINT", "tcp/127.0.0.1:7447")])
    )
    session = zenoh.open(config)
    publishers = {}
    publisher_lock = threading.Lock()

    def publish(key, payload):
        with publisher_lock:
            if key not in publishers:
                publishers[key] = session.declare_publisher(key)
            publishers[key].put(payload)

    forwarder = Forwarder(
        os.environ.get("KUKSA_HOST", "127.0.0.1"),
        int(os.environ.get("KUKSA_PORT", "30555")),
        publish,
        parse_allowlist(os.environ.get("KUKSA_SIGNAL_ALLOWLIST", DEFAULT_ALLOWLIST)),
    )
    signal.signal(signal.SIGTERM, lambda *_: forwarder.stop.set())
    try:
        forwarder.run()
    except KeyboardInterrupt:
        pass
    finally:
        session.close()


if __name__ == "__main__":
    main()
