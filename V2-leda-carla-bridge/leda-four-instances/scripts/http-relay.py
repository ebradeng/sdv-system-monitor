"""Relay guest HTTP posts to the shared Windows receiver."""

import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGET = f"http://host.docker.internal:{int(os.environ.get('HOST_RECEIVER_PORT', '18080'))}"


class Relay(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 65536:
                raise ValueError("invalid content length")
            body = self.rfile.read(length)
            request = urllib.request.Request(
                TARGET + self.path,
                data=body,
                headers={"Content-Type": self.headers.get("Content-Type", "application/json")},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                status = response.status
        except (KeyError, ValueError) as error:
            print(f"Invalid relay request: {error}", flush=True)
            status = 400
        except urllib.error.HTTPError as error:
            print(f"Receiver rejected update: HTTP {error.code}", flush=True)
            status = error.code
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            print(f"Receiver unavailable: {error}", flush=True)
            status = 502
        self.send_response(status)
        self.end_headers()


if __name__ == "__main__":
    print(f"Relaying guest HTTP posts to {TARGET}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 18080), Relay).serve_forever()
