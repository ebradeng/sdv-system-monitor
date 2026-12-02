#!/bin/sh
set -eu

fail() {
    echo "Leda bootstrap failed; inspect the preceding error" >&2
    touch /tmp/sdv-bootstrap-error
}
trap fail EXIT

vehicle_id=${VEHICLE_ID:-sdv1}
case "$vehicle_id" in
    ''|*[!a-zA-Z0-9_-]*) echo "Invalid VEHICLE_ID: $vehicle_id" >&2; exit 1 ;;
esac

signal=${SDV_SIGNAL:-Vehicle.Exterior.AirTemperature}
case "$signal" in
    Vehicle.*) ;;
    *) echo "SDV_SIGNAL must be a VSS path starting with Vehicle.: $signal" >&2; exit 1 ;;
esac
case "$signal" in
    *[!a-zA-Z0-9.]*|*..*|*.) echo "Invalid SDV_SIGNAL: $signal" >&2; exit 1 ;;
esac

http_url=${SDV_HTTP_URL:-https://sdv-http-receiver-418057313473.northamerica-northeast2.run.app}
case "$http_url" in
    http://*|https://*) ;;
    *) echo "SDV_HTTP_URL must start with http:// or https://: $http_url" >&2; exit 1 ;;
esac
case "$http_url" in
    *[!a-zA-Z0-9.:/_-]*) echo "Invalid SDV_HTTP_URL: $http_url" >&2; exit 1 ;;
esac

ssh_opts="-o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
echo "Waiting for Leda SSH..."
attempt=0
until ssh $ssh_opts -p 2222 root@127.0.0.1 true; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 120 ]; then
        echo "Timed out waiting for Leda" >&2
        exit 1
    fi
    sleep 5
done

for image in zenoh-1.10.1.tar sdv-telemetry-tire-v1.tar; do
    if [ ! -f "/startup_mounts/images/$image" ]; then
        echo "Missing image archive: /startup_mounts/images/$image" >&2
        exit 1
    fi
done

key_file=/startup_mounts/secrets/cloud_api_key
if [ ! -f "$key_file" ] || ! python3 -c 'import pathlib, sys; key = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").strip(); sys.exit(0 if key and "\n" not in key and "\r" not in key else 1)' "$key_file"; then
    echo "Missing, empty, or invalid cloud API key file: $key_file" >&2
    exit 1
fi

ssh $ssh_opts -p 2222 root@127.0.0.1 \
    'umask 077; mkdir -p /run/sdv-secrets; chmod 700 /run/sdv-secrets; cat > /run/sdv-secrets/cloud_api_key; chmod 600 /run/sdv-secrets/cloud_api_key' < "$key_file"

ssh $ssh_opts -p 2222 root@127.0.0.1 mkdir -p /data/sdv-images
scp $ssh_opts -P 2222 /startup_mounts/images/zenoh-1.10.1.tar \
    /startup_mounts/images/sdv-telemetry-tire-v1.tar root@127.0.0.1:/data/sdv-images/

ssh $ssh_opts -p 2222 root@127.0.0.1 sh -s -- "$vehicle_id" "$signal" "$http_url" <<'GUEST'
set -eu
vehicle_id=$1
signal=$2
http_url=$3
attempt=0
until kanto-cm list >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo "Timed out waiting for Kanto" >&2
        exit 1
    fi
    sleep 5
done

ctr --namespace kanto-cm images import /data/sdv-images/zenoh-1.10.1.tar
ctr --namespace kanto-cm images import /data/sdv-images/sdv-telemetry-tire-v1.tar

ensure_container() {
    name=$1
    image=$2
    shift 2
    if kanto-cm get --name "$name" >/dev/null 2>&1; then
        actual=$(kanto-cm get --name "$name" | python3 -c 'import json,sys; print(json.load(sys.stdin)["image"]["name"])')
        if [ "$actual" != "$image" ]; then
            echo "$name already exists with unexpected image $actual; refusing to replace it" >&2
            exit 1
        fi
        if ! kanto-cm get --name "$name" | python3 -c '
import json, sys
data = json.load(sys.stdin)
expected = sys.argv[1:]
actual = (data.get("config") or {}).get("cmd") or []
if data["host_config"]["network_mode"] != "host" or (expected and actual != expected):
    print("Existing container configuration does not match bootstrap; refusing to replace it", file=sys.stderr)
    sys.exit(1)
if data["container_name"] == "sdv-http-bridge":
    mounts = data.get("mount_points") or []
    if not any(m.get("source") == "/run/sdv-secrets" and m.get("destination") == "/run/sdv-secrets" for m in mounts):
        print("Existing bridge has no secret mount", file=sys.stderr)
        sys.exit(1)
' "$@"; then
            echo "Configuration mismatch for $name" >&2
            exit 1
        fi
        running=$(kanto-cm get --name "$name" | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"]["running"])')
        if [ "$running" = "True" ]; then
            echo "$name is already running"
            return
        fi
    else
        if [ "$name" = "sdv-http-bridge" ]; then
            kanto-cm create --name "$name" --network host --rp unless-stopped \
                --mp /run/sdv-secrets:/run/sdv-secrets "$image" "$@"
        else
            kanto-cm create --name "$name" --network host --rp unless-stopped "$image" "$@"
        fi
    fi
    kanto-cm start --name "$name"
    attempt=0
    while [ "$(kanto-cm get --name "$name" | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"]["running"])')" != "True" ]; do
        attempt=$((attempt + 1))
        if [ "$attempt" -ge 30 ]; then
            echo "$name did not reach running state" >&2
            exit 1
        fi
        sleep 2
    done
}

ensure_container zenoh-router docker.io/eclipse/zenoh:1.10.1
ensure_container sdv-tire-connector docker.io/library/sdv-telemetry:tire-v1 \
    python /app/zenoh_connector.py --host 127.0.0.1 --port 30555 \
    --vehicle-id "$vehicle_id" --connect tcp/127.0.0.1:7447
ensure_container sdv-signal-connector docker.io/library/sdv-telemetry:tire-v1 \
    python /app/generic_signal.py bridge --host 127.0.0.1 --port 30555 \
    --signal "$signal" --vehicle-id "$vehicle_id" --connect tcp/127.0.0.1:7447
ensure_container sdv-http-bridge docker.io/library/sdv-telemetry:tire-v1 \
    sh -c "SDV_API_KEY=\"\$(cat /run/sdv-secrets/cloud_api_key)\"; export SDV_API_KEY; exec python /app/zenoh_to_cloud.py --connect tcp/127.0.0.1:7447 --url $http_url"

# Leda's own auto-deployer pulls the Kuksa databroker from ghcr.io on first boot.
# If that pull fails (for example a 503 from ghcr.io) it does not try again, so
# restart it until the databroker is running.
databroker_running() {
    kanto-cm list | awk -F'|' '{gsub(/[ \t]/, "", $2); gsub(/[ \t]/, "", $4)} $2 == "databroker" && $4 == "Running" {found = 1} END {exit !found}'
}
attempt=0
until databroker_running; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo "Kuksa databroker did not start; check: journalctl -u kanto-auto-deployer" >&2
        exit 1
    fi
    if [ $((attempt % 16)) -eq 0 ]; then
        echo "Kuksa databroker not running yet; restarting kanto-auto-deployer"
        systemctl restart kanto-auto-deployer
    fi
    sleep 15
done
echo "Kuksa databroker is running"
GUEST

touch /tmp/sdv-bootstrap-ready
trap - EXIT
echo "Leda bootstrap completed; carrying $signal, HTTP target is $http_url"
