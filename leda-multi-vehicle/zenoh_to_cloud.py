"""Zenoh to cloud bridge.

Receives the car's messages over Zenoh and sends each one to the
Google Cloud HTTP receiver (which publishes it to Pub/Sub -> Splunk).
It keeps one HTTPS connection open and reuses it, because opening a new
secure connection for every message is slow (about 2 s each inside an
emulated Leda), and messages would pile up faster than they are sent.

The API key is read from the SDV_API_KEY environment variable:
    export SDV_API_KEY='...'

Usage:  python zenoh_to_cloud.py
"""
import argparse
import http.client
import json
import os
import queue
import threading
import urllib.parse

import zenoh

CLOUD_URL = "https://sdv-http-receiver-418057313473.northamerica-northeast2.run.app"


def open_zenoh(listen=None, connect=None):
    """Open a session that listens for a peer or connects to a router."""
    conf = zenoh.Config()
    if connect:
        conf.insert_json5("mode", '"client"')
        conf.insert_json5("connect/endpoints", json.dumps([connect]))
    else:
        conf.insert_json5("listen/endpoints", json.dumps([listen]))
    return zenoh.open(conf)


class CloudSender:
    """POSTs JSON messages over one reused HTTP(S) connection."""

    def __init__(self, url, api_key, timeout=15):
        parts = urllib.parse.urlsplit(url)
        self.https = parts.scheme == "https"
        self.host = parts.hostname
        self.port = parts.port
        self.path = parts.path or "/"
        self.headers = {"Content-Type": "application/json", "X-API-Key": api_key}
        self.timeout = timeout
        self.conn = None

    def _open(self):
        cls = http.client.HTTPSConnection if self.https else http.client.HTTPConnection
        return cls(self.host, self.port, timeout=self.timeout)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def send(self, body):
        """POST one message. Returns the HTTP status code (or None if unreachable).

        If the reused connection was closed by the server in the meantime, the
        first try fails, so it reconnects and tries once more.
        """
        for attempt in (1, 2):
            if self.conn is None:
                self.conn = self._open()
            try:
                self.conn.request("POST", self.path, body=body.encode("utf-8"), headers=self.headers)
                response = self.conn.getresponse()
                response.read()
                if response.getheader("Connection", "").lower() == "close":
                    self.close()
                return response.status
            except (http.client.HTTPException, OSError) as error:
                self.close()
                if attempt == 2:
                    print(f"Can't reach the cloud: {error}", flush=True)
                    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=CLOUD_URL)
    endpoints = parser.add_mutually_exclusive_group()
    endpoints.add_argument("--listen", default=None,
                           help="where the Zenoh connector connects to")
    endpoints.add_argument("--connect", default=None,
                           help="existing Zenoh router endpoint")
    args = parser.parse_args()

    api_key = os.environ.get("SDV_API_KEY")
    if not api_key:
        raise SystemExit("Set the API key first:  export SDV_API_KEY='...'")

    # Zenoh delivers messages on its own thread; a queue hands them to the sender.
    messages = queue.Queue()
    session = open_zenoh(args.listen or "tcp/127.0.0.1:7447", args.connect)
    session.declare_subscriber(
        "sdv/**", lambda sample: messages.put((str(sample.key_expr), sample.payload.to_string())))
    print(f"Forwarding Zenoh 'sdv/**' to {args.url} (Ctrl+C to stop)", flush=True)

    cloud = CloudSender(args.url, api_key)

    def sender():
        while True:
            key, body = messages.get()
            status = cloud.send(body)
            result = "sent" if status == 200 else f"FAILED (HTTP {status})"
            print(f"{key} -> cloud: {result}", flush=True)

    threading.Thread(target=sender, daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        session.close()


if __name__ == "__main__":
    main()
