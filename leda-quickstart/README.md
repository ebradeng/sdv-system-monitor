# SDV System Monitor: Leda quickstart

This is the final eight-sensor Leda deployment. The earlier tire-only implementation is retained in Git history and `../leda/`. The generated image archives and Cloud Run key are not stored in Git.

## Data flow

`mock_vehicle_sensors.py` (Windows) -> KUKSA Databroker (`localhost:55555`) -> `sdv-sensor-connector` (inside Leda) -> Zenoh router -> `sdv-http-bridge` -> Cloud Run -> Pub/Sub -> local Splunk HEC bridge -> Splunk dashboard.

Each changed KUKSA value becomes one JSON event on `sdv/<vehicleId>/sensor`:

```json
{"vehicleId":"sdv1","timestamp":"2026-12-02T03:25:00+00:00","signal":"battery_charge_pct","value":84.9}
```

The connector subscribes only to the eight mock signal paths. To integrate CARLA, register speed and position VSS paths in KUKSA and add those paths to `PATH_TO_SIGNAL` in `zenoh_connector.py`. The cloud bridge already subscribes to `sdv/**` and forwards the JSON payload unchanged. Units for CARLA coordinates and speed must be agreed with the teammate.

## Prepare the images (Windows PowerShell in this folder)

```powershell
New-Item -ItemType Directory -Force images
docker pull --platform linux/amd64 eclipse/zenoh:1.10.1
docker image save --output images\zenoh-1.10.1.tar eclipse/zenoh:1.10.1
docker build --platform linux/amd64 -f Dockerfile.telemetry -t sdv-telemetry:sensors-v2 .
docker image save --output images\sdv-telemetry-sensors-v2.tar sdv-telemetry:sensors-v2
```

The image build context is controlled by `.dockerignore`, which must include both `mock_vehicle_sensors.py` and `zenoh_connector.py`. Do not rebuild under the old `tire-v1` tag.

## Fresh deployment

Store the Cloud Run API key as a single line in `secrets/cloud_api_key` (never commit it). `compose.yaml` maps host KUKSA port 55555, Zenoh 7447, and Zenoh REST 8001 to guest port 8000, keeping host Splunk Web on 8000.

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
docker compose logs --tail=50 leda_car_1
```

Bootstrap loads the two image tarballs into Kanto and starts `zenoh-router`, `sdv-sensor-connector`, and `sdv-http-bridge`. The mock itself runs separately on Windows:

```powershell
.\.venv\Scripts\python.exe .\mock_vehicle_sensors.py --host 127.0.0.1 --port 55555
```

You may need `py -3.11 -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` before running the mock.

## Upgrade an already running tire-only guest without deleting it

The existing old `sdv-tire-connector` must remain **Stopped**, and the old `sdv-http-bridge` can continue running (its code is unchanged). Stop the temporary Windows `zenoh_connector.py` before starting the new Kanto connector, to avoid duplicates.

After building and saving the `sensors-v2` image archive, run from the quickstart folder:

```powershell
docker exec leda_1 scp -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -P 2222 /startup_mounts/images/sdv-telemetry-sensors-v2.tar root@127.0.0.1:/data/sdv-images/
docker exec leda_1 ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 ctr --namespace kanto-cm images import /data/sdv-images/sdv-telemetry-sensors-v2.tar
docker exec leda_1 ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm create --name sdv-sensor-connector --network host --rp unless-stopped docker.io/library/sdv-telemetry:sensors-v2 python /app/zenoh_connector.py --host 127.0.0.1 --port 30555 --vehicle-id sdv1 --connect tcp/127.0.0.1:7447
docker exec leda_1 ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm start --name sdv-sensor-connector
```

Verify `kanto-cm list` and `kanto-cm logs --tail 20 --name sdv-sensor-connector`; confirm cloud bridge logs and Splunk events. If `sdv-sensor-connector` already exists, **do not run create again**: inspect it with `kanto-cm list` and start it if stopped.

The new `bootstrap-leda.sh` recognizes an existing working legacy HTTP bridge and does not replace it; it also refuses to run with a legacy tire connector that is still running. The old guest filesystem is held in the outer Docker container; recreating that container may lose its data.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest test_zenoh_connector.py -v
```

The new connector publishes individual sensor messages without waiting for all eight readings. Sensor values that do not change may not be re-published every second. The Cloud Run bridge currently posts messages sequentially and may queue events under heavy load.
