#!/bin/sh
set -eu

rm -f /tmp/sdv-bootstrap-ready /tmp/sdv-bootstrap-error
python3 -u /startup_mounts/scripts/http-relay.py &
relay_pid=$!
echo "$relay_pid" > /tmp/sdv-http-relay.pid
sleep 1
if ! kill -0 "$relay_pid" 2>/dev/null; then
    echo "HTTP relay failed to start" >&2
    exit 1
fi
/bin/sh /startup_mounts/scripts/bootstrap-leda.sh &
exec /bin/bash /docker/leda-quickstart-docker-entrypoint-x86.sh
