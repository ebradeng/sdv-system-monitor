#!/bin/sh
set -eu

fail() {
    echo "Leda bootstrap failed; inspect the preceding error" >&2
    touch /tmp/sdv-bootstrap-error
}
trap fail EXIT

vehicle_id=${VEHICLE_ID:-}
case "$vehicle_id" in
    ''|*[!a-zA-Z0-9_-]*) echo "Invalid VEHICLE_ID: $vehicle_id" >&2; exit 1 ;;
esac

http_target=${HTTP_TARGET_URL:-http://10.0.2.2:18080}
case "$http_target" in
    http://*|https://*) ;;
    *) echo "Invalid HTTP_TARGET_URL: $http_target" >&2; exit 1 ;;
esac
case "$http_target" in
    *[[:space:]]*) echo "Invalid HTTP_TARGET_URL: $http_target" >&2; exit 1 ;;
esac

# An https:// target is treated as the cloud endpoint and needs the API key.
cloud=false
case "$http_target" in
    https://*) cloud=true ;;
esac
key_file=/startup_mounts/secrets/cloud_api_key
if [ "$cloud" = true ]; then
    if [ ! -f "$key_file" ] || ! python3 -c 'import pathlib, sys; key = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").strip(); sys.exit(0 if key and "\n" not in key and "\r" not in key else 1)' "$key_file"; then
        echo "Missing, empty, or invalid cloud API key file: $key_file" >&2
        exit 1
    fi
fi

for image in zenoh-1.10.1.tar sdv-signal-bridge-0.1.tar kuksa-databroker-0.6.1.tar; do
    if [ ! -f "/startup_mounts/images/$image" ]; then
        echo "Missing image archive: /startup_mounts/images/$image" >&2
        exit 1
    fi
done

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

if [ "$cloud" = true ]; then
    ssh $ssh_opts -p 2222 root@127.0.0.1 \
        'umask 077; mkdir -p /run/sdv-secrets; chmod 700 /run/sdv-secrets; cat > /run/sdv-secrets/cloud_api_key; chmod 600 /run/sdv-secrets/cloud_api_key' < "$key_file"
fi

ssh $ssh_opts -p 2222 root@127.0.0.1 mkdir -p /data/sdv-images
scp $ssh_opts -P 2222 /startup_mounts/images/zenoh-1.10.1.tar \
    /startup_mounts/images/sdv-signal-bridge-0.1.tar \
    /startup_mounts/images/kuksa-databroker-0.6.1.tar root@127.0.0.1:/data/sdv-images/

ssh $ssh_opts -p 2222 root@127.0.0.1 sh -s -- "$vehicle_id" "$http_target" "$cloud" <<'GUEST'
set -eu
vehicle_id=$1
http_target=$2
cloud=$3
systemctl set-environment "VEHICLE_ID=$vehicle_id"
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
ctr --namespace kanto-cm images import /data/sdv-images/sdv-signal-bridge-0.1.tar
ctr --namespace kanto-cm images import /data/sdv-images/kuksa-databroker-0.6.1.tar

# Leda ships Databroker 0.4.1, which drops repeated identical values. 0.6.1
# delivers them and still serves the sdv.databroker.v1 API used by Leda's
# HVAC and seat services (removed in 0.7.0), enabled by --enable-databroker-v1.
databroker_image=ghcr.io/eclipse-kuksa/kuksa-databroker:0.6.1
manifest=/data/var/containers/manifests/databroker.json
attempt=0
until [ -f "$manifest" ]; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
        echo "Timed out waiting for the Databroker manifest" >&2
        exit 1
    fi
    sleep 5
done
current=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["image"]["name"])' "$manifest")
if [ "$current" != "$databroker_image" ]; then
    [ -f /data/sdv-databroker.manifest.orig ] || cp "$manifest" /data/sdv-databroker.manifest.orig
    python3 -c '
import json, sys
path, image = sys.argv[1:]
manifest = json.load(open(path))
manifest["image"]["name"] = image
manifest["config"]["cmd"] = ["--insecure", "--address", "0.0.0.0", "--enable-databroker-v1"]
json.dump(manifest, open(path, "w"), indent=4)
' "$manifest" "$databroker_image"
    kanto-cm remove -f --name databroker >/dev/null 2>&1 || true
    systemctl restart kanto-auto-deployer
    attempt=0
    until kanto-cm get --name databroker 2>/dev/null | python3 -c '
import json, sys
data = json.load(sys.stdin)
sys.exit(0 if data["state"]["running"] and data["image"]["name"] == sys.argv[1] else 1)
' "$databroker_image"; do
        attempt=$((attempt + 1))
        if [ "$attempt" -ge 60 ]; then
            echo "Databroker did not reach running state on $databroker_image" >&2
            exit 1
        fi
        sleep 5
    done
    # Leda's own clients connected to the old broker; reconnect them.
    for client in seatservice-example hvacservice-example feedercan feedergps; do
        if kanto-cm get --name "$client" >/dev/null 2>&1; then
            kanto-cm stop -f --name "$client" >/dev/null 2>&1 || true
            kanto-cm start --name "$client" >/dev/null 2>&1 || true
        fi
    done
fi

# The earlier provider wrote Zenoh values back to Kuksa, which loops on 0.6.1.
if kanto-cm get --name sdv-sensor-provider >/dev/null 2>&1; then
    kanto-cm remove -f --name sdv-sensor-provider
fi

# Leda's demo feeders and services write signals on their own, which would mix
# with values from CARLA or a local script, so keep them stopped.
for feeder in feedercan feedergps seatservice-example hvacservice-example; do
    kanto-cm stop -f --name "$feeder" >/dev/null 2>&1 || true
done

ensure_container() {
    name=$1
    image=$2
    mount=$3
    shift 3
    if kanto-cm get --name "$name" >/dev/null 2>&1; then
        if ! kanto-cm get --name "$name" | python3 -c '
import json, sys
data = json.load(sys.stdin)
image, mount, *expected = sys.argv[1:]
actual = (data.get("config") or {}).get("cmd") or []
mounts = data.get("mount_points") or []
if (data["image"]["name"] != image or data["host_config"]["network_mode"] != "host"
        or (expected and actual != expected)
        or (mount and not any(m.get("source") == mount and m.get("destination") == mount for m in mounts))):
    print("Existing container configuration does not match bootstrap; refusing to replace it", file=sys.stderr)
    sys.exit(1)
' "$image" "$mount" "$@"; then
            echo "Configuration mismatch for $name" >&2
            exit 1
        fi
        running=$(kanto-cm get --name "$name" | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"]["running"])')
        if [ "$running" = "True" ]; then
            echo "$name is already running"
            return
        fi
    elif [ -n "$mount" ]; then
        kanto-cm create --name "$name" --network host --rp unless-stopped \
            --mp "$mount:$mount" "$image" "$@"
    else
        kanto-cm create --name "$name" --network host --rp unless-stopped "$image" "$@"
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

ensure_container zenoh-router docker.io/eclipse/zenoh:1.10.1 ""
ensure_container sdv-kuksa-to-zenoh docker.io/library/sdv-signal-bridge:0.1 "" \
    python /app/kuksa_to_zenoh.py
if [ "$cloud" = true ]; then
    ensure_container sdv-zenoh-to-http docker.io/library/sdv-signal-bridge:0.1 /run/sdv-secrets \
        env "VEHICLE_ID=$vehicle_id" "HTTP_TARGET_URL=$http_target" \
        SDV_API_KEY_FILE=/run/sdv-secrets/cloud_api_key python /app/zenoh_to_http.py
else
    ensure_container sdv-zenoh-to-http docker.io/library/sdv-signal-bridge:0.1 "" \
        env "VEHICLE_ID=$vehicle_id" "HTTP_TARGET_URL=$http_target" python /app/zenoh_to_http.py
fi
GUEST

touch /tmp/sdv-bootstrap-ready
trap - EXIT
echo "Leda bootstrap completed; HTTP target is $http_target."
