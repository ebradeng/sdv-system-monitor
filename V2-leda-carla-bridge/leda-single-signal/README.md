# Leda single-signal local test

This deployment is independent of the preserved `../../leda-quickstart`
tire-pressure example. It boots Leda in Docker, replaces Leda's Kuksa Databroker
0.4.1 with 0.6.1, then uses Kanto to start the Zenoh 1.10.1 router and two
containers from one generic image, `sdv-signal-bridge`:

1. `sdv-kuksa-to-zenoh` discovers every sensor and actuator in the Databroker,
   subscribes to them, and publishes each update to Zenoh key `Vehicle/<path>`
   with payload `{"value": ..., "timestamp": ...}`. It only reads from Kuksa;
   nothing from Zenoh is written back.
2. `sdv-zenoh-to-http` subscribes to `Vehicle/**` and posts one JSON object per
   update to a receiver. The default receiver runs in the outer Docker
   container; nothing is sent to Cloud Run.

```json
{"vehicleId": "1", "signal": "Vehicle.Speed", "value": 32.5, "timestamp": "2026-01-01T00:00:00+00:00"}
```

The value keeps its JSON type. The timestamp is the one the Databroker stored
with the update. Repeated identical values are forwarded as separate messages.
See [SystemDesign.md](../../SystemDesign.md) for why 0.6.1 was chosen and for the
limitations: the HVAC and seat services were only checked through their logs,
and the GPS feeder's log was inconclusive.

Set `VEHICLE_ID` or `HTTP_TARGET_URL` in `compose.yaml` (or the environment
that runs Compose). Bootstrap passes them to the bridge containers; it is not a
permanent system-wide login variable. If a container already exists with a
different command, bootstrap refuses to replace it: remove it with
`kanto-cm remove -f --name <name>` and rerun bootstrap.

## Run the local test

1. Make sure the three archives exist in `images/` (see below).
2. From this folder: `docker compose up -d`. The first boot takes several
   minutes. Wait until `docker compose ps` shows `healthy`.
3. Watch deliveries: `docker compose logs -f leda_single_signal` and look for
   `Local telemetry:` lines. Nothing appears until you write a signal: Leda's
   own feeders and services are stopped at bootstrap (see below).
4. Send values with `mock_speed.py` or `carla\myTrafficExample.py` (see below).
5. Stop with `docker compose stop`; `docker compose up -d` starts the same
   guest again. `docker compose down` deletes the guest.

No credentials are needed: the target is the receiver inside the outer
container (`http://10.0.2.2:18080`).

## Switch to the cloud test

Only do this once cloud testing is authorized. Any `https://` target is treated
as the cloud endpoint.

1. Create `secrets/cloud_api_key` in this folder containing the Cloud Run API
   key on a single line. The folder is ignored by Git. Do not paste the key into
   source, logs, chat or shell history. Bootstrap copies it into the guest at
   `/run/sdv-secrets` (mode 0600) and mounts it into the bridge, which sends it
   as the `X-API-Key` header; the key is not part of the container command.
2. Take the Cloud Run URL from `CLOUD_URL` in
   `../../leda-quickstart/zenoh_to_cloud.py` and start with it:

   ```powershell
   $env:HTTP_TARGET_URL = "https://<cloud-run-url>"
   docker compose up -d
   ```

   Changing the variable recreates the outer container, which discards the old
   guest and builds a new one, so wait for `healthy` again. Bootstrap fails
   with a clear message if the key file is missing or empty.
3. Confirm delivery with `kanto-cm logs --tail 20 --name sdv-zenoh-to-http`
   (see below): `Forwarded ...: HTTP 200` means the cloud accepted a message.
   `Dropped ...` lines give the HTTP error, such as 401 for a wrong key.

To go back to local mode: `Remove-Item Env:HTTP_TARGET_URL; docker compose up -d`.

Cloud mode is implemented but has not been run against Cloud Run. The cloud
receiver must accept the per-signal contract above; see
[SystemDesign.md](../../SystemDesign.md) for the cloud-side coordination still
open.

## Prepare image archives

Archives are ignored by Git. Create them from this folder in PowerShell:

```powershell
New-Item -ItemType Directory -Force images
Copy-Item ..\..\leda-quickstart\images\zenoh-1.10.1.tar images\
docker pull ghcr.io/eclipse-kuksa/kuksa-databroker:0.6.1
docker save -o images\kuksa-databroker-0.6.1.tar ghcr.io/eclipse-kuksa/kuksa-databroker:0.6.1
docker build --platform linux/amd64 -t sdv-signal-bridge:0.1 bridge
docker save -o images\sdv-signal-bridge-0.1.tar sdv-signal-bridge:0.1
```

Bridge unit tests run in the built image:

```powershell
docker run --rm -w /app -v "${PWD}\bridge\test_bridge.py:/app/test_bridge.py" sdv-signal-bridge:0.1 python -m unittest test_bridge
```

If the earlier quickstart's Zenoh archive is missing, prepare it first using
the [quickstart instructions](../../leda-quickstart/README.md#prepare-image-archives).

## Run and inspect

```powershell
docker compose up -d
docker compose ps
docker compose logs -f leda_single_signal
```

Healthy means bootstrap completed and the local receiver is running, not
that a signal was delivered. Bootstrap errors appear in the logs. The first
boot takes several minutes. Inspect the Kanto containers with:

```powershell
docker exec leda_single_signal_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm list
docker exec leda_single_signal_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-kuksa-to-zenoh
docker exec leda_single_signal_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-zenoh-to-http
```

Look for `Local telemetry:` lines in the Compose logs. Bootstrap stops Leda's
own writers (`feedercan`, `feedergps`, `seatservice-example`,
`hvacservice-example`) on every boot, so only signals written by your own
scripts reach the pipeline. The bridge still forwards every signal, so new
signal types need no reconfiguration, only signals that exist in the
Databroker's VSS catalog. To restrict the pipeline to specific signals
(optional, not enabled), set `KUKSA_SIGNAL_ALLOWLIST` to a comma-separated
list of VSS paths for `kuksa_to_zenoh.py`. Bootstrap does not pass it today, so
this means changing the default in the script (or the bridge container's
command in `bootstrap-leda.sh`) and rebuilding the bridge image.

To send your own values, start the mock sensor on Windows (host port `55556`,
leaving the tire-pressure example's `55555` free):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\mock_speed.py
```

CARLA: run `..\..\carla\myTrafficExample.py` from a Python environment with
`carla` and `kuksa-client` installed. It spawns one autopilot car and writes
`Vehicle.Speed` (km/h) and `Vehicle.CurrentLocation.Latitude`/`Longitude`
once a second to `127.0.0.1:55556` (`--kuksa-host` and `--kuksa-port` change
this). Running it together with `mock_speed.py` interleaves their
`Vehicle.Speed` values.

The bridge code is baked into the image, so after changing it rebuild and
re-save the image, remove the two bridge containers with `kanto-cm remove -f`,
and rerun bootstrap (or recreate the guest). New signals registered after
start are picked up within 30 seconds.

The VM filesystem is inside the outer container. Recreating or deleting it
(`docker compose down`) discards guest data; back up anything needed first.
