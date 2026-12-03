"""Shared local HTTP test receiver for all four vehicles."""

import argparse
import json
import logging
import math
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = logging.getLogger("receiver")


def valid_value(value):
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(valid_value(item) for item in value)
    return value is not None and isinstance(value, (str, bool, int))


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {"vehicleId", "signal", "value", "timestamp"}:
        raise ValueError("expected vehicleId, signal, value, and timestamp")
    if payload["vehicleId"] not in ("1", "2", "3", "4"):
        raise ValueError("unknown vehicle ID")
    if not isinstance(payload["signal"], str) or not payload["signal"].startswith("Vehicle."):
        raise ValueError("invalid signal")
    if not valid_value(payload["value"]):
        raise ValueError("invalid signal value")
    timestamp = payload["timestamp"]
    if not isinstance(timestamp, str) or datetime.fromisoformat(timestamp).utcoffset() is None:
        raise ValueError("timestamp must have a UTC offset")


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 65536:
                raise ValueError("invalid content length")
            payload = json.loads(self.rfile.read(length))
            validate(payload)
        except (KeyError, ValueError, UnicodeDecodeError) as error:
            LOG.warning("Invalid update: %s", error)
            self.send_response(400)
        else:
            LOG.info("Local telemetry: %s", json.dumps(payload, allow_nan=False))
            self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        LOG.info("%s - %s", self.address_string(), format % args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18080)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    LOG.info("Shared receiver listening at 127.0.0.1:%s", args.port)
    ThreadingHTTPServer(("127.0.0.1", args.port), Receiver).serve_forever()


if __name__ == "__main__":
    main()
