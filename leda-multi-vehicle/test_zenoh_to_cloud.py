import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import zenoh_to_cloud
from zenoh_to_cloud import CloudSender


def start_receiver(close_each=False):
    """A local HTTP/1.1 receiver that records requests and counts connections."""
    seen = {"connections": 0, "requests": []}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            seen["connections"] += 1
            super().setup()

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen["requests"].append((self.path, self.headers["Content-Type"],
                                     self.headers["X-API-Key"], body))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            if close_each:
                self.send_header("Connection", "close")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


def test_sends_json_post_with_api_key():
    server, seen = start_receiver()
    sender = CloudSender(f"http://127.0.0.1:{server.server_port}/ingest", "secret")
    assert sender.send('{"vehicleId": "sdv1"}') == 200
    assert seen["requests"] == [("/ingest", "application/json", "secret", b'{"vehicleId": "sdv1"}')]
    server.shutdown()


def test_reuses_one_connection_for_many_messages():
    server, seen = start_receiver()
    sender = CloudSender(f"http://127.0.0.1:{server.server_port}", "k")
    assert all(sender.send(json.dumps({"n": i})) == 200 for i in range(5))
    assert len(seen["requests"]) == 5
    assert seen["connections"] == 1
    server.shutdown()


def test_reconnects_when_the_server_closes_the_connection():
    server, seen = start_receiver(close_each=True)
    sender = CloudSender(f"http://127.0.0.1:{server.server_port}", "k")
    assert all(sender.send("{}") == 200 for _ in range(3))
    assert len(seen["requests"]) == 3
    server.shutdown()


def test_unreachable_cloud_returns_none():
    sender = CloudSender("http://127.0.0.1:9", "k", timeout=1)  # nothing listens on port 9
    assert sender.send("{}") is None


def test_router_connection_uses_client_mode(monkeypatch):
    settings = {}

    class Config:
        def insert_json5(self, key, value):
            settings[key] = json.loads(value)

    monkeypatch.setattr(zenoh_to_cloud.zenoh, "Config", Config)
    monkeypatch.setattr(zenoh_to_cloud.zenoh, "open", lambda config: config)
    zenoh_to_cloud.open_zenoh(connect="tcp/127.0.0.1:7447")
    assert settings == {
        "mode": "client",
        "connect/endpoints": ["tcp/127.0.0.1:7447"],
    }


def test_listen_mode_is_preserved(monkeypatch):
    settings = {}

    class Config:
        def insert_json5(self, key, value):
            settings[key] = json.loads(value)

    monkeypatch.setattr(zenoh_to_cloud.zenoh, "Config", Config)
    monkeypatch.setattr(zenoh_to_cloud.zenoh, "open", lambda config: config)
    zenoh_to_cloud.open_zenoh(listen="tcp/127.0.0.1:7447")
    assert settings == {"listen/endpoints": ["tcp/127.0.0.1:7447"]}
