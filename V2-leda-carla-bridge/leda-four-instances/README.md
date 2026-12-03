# Four Leda instances

This folder contains the latest system version used to record the demo video.
Compose can start up to four Leda
guests; a Windows bridge routes CARLA updates to the matching Kuksa Databroker.
Each guest forwards individual signals through Zenoh to an HTTP receiver,
which can be local or hosted on Cloud Run:

```text
CARLA -> localhost:18081 bridge -> Kuksa -> Zenoh
  -> Leda HTTP forwarder -> outer-container relay -> local receiver or Cloud Run
```

| Vehicle | Leda container | Kuksa TCP port |
|---|---|---|
| `1` | `leda_four_1` | `15556` |
| `2` | `leda_four_2` | `15557` |
| `3` | `leda_four_3` | `15558` |
| `4` | `leda_four_4` | `15559` |

## Host capacity and tested configurations

The development host used for the demo had an NVIDIA GeForce RTX 4060 Ti GPU,
an AMD Ryzen 7 7700 8-core processor, and 32.0 GB of DDR5 memory. On this host,
the practical configurations were:

- Four Leda Docker instances running at the same time, without CARLA.
- Two Leda Docker instances running at the same time alongside the CARLA
  server, the CARLA Python script, the Python bridge, and the mock sensor
  script.

These are observed limits for this host, not minimum or maximum requirements
for every computer. Each quickstart guest is configured with 2 GiB of RAM and
four emulated CPUs. Running CARLA and all four guests together puts substantial
pressure on host memory and is not the configuration used for the demo. The
four-instance-without-CARLA cloud test and the two-instance-with-CARLA cloud
test below keep to the configurations that fit this development host.

IDs never move to another instance. The bridge checks Docker's startup health
and Kuksa connectivity for each instance every two seconds. Until both are
available it logs and drops that vehicle's updates; it does not queue or retry
them. Other vehicles continue independently. Docker health does not prove the
downstream subscription is ready, so some early updates can be lost.

The bridge accepts `POST /updates` on Windows loopback. Its JSON body is:

```json
{"vehicleId":"1","signals":{"Vehicle.Speed":32.5,"Vehicle.CurrentLocation.Latitude":52.0,"Vehicle.CurrentLocation.Longitude":13.0}}
```

Signals must be nonempty `Vehicle.` paths with JSON scalar values. Kuksa
validates their registered types. The receiver logs one object per signal:
`vehicleId`, `signal`, `value`, and `timestamp`. The timestamp is the one
stored by Kuksa, not necessarily CARLA's original measurement time. Updates
can arrive out of order.

## Prerequisites and setup

The Compose file reuses the three read-only image archives in
`../leda-single-signal/images/`: `zenoh-1.10.1.tar`,
`sdv-signal-bridge-0.1.tar`, and `kuksa-databroker-0.6.1.tar`. These archives
are ignored by Git; if needed, follow the
[single-signal archive preparation steps](../leda-single-signal/README.md#prepare-image-archives).
The earlier quickstarts use different telemetry images. Nothing in that folder
is modified by this setup. You need Docker Desktop, Python 3.12, CARLA 0.9.16
for the CARLA test, and a Python environment with the matching CARLA Python
package for `carla_four.py`.

From this folder in PowerShell, create a separate environment for the bridge:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For cloud tests, create `secrets\cloud_api_key` with the Cloud Run API key as
one line of UTF-8 text without a byte-order mark. The `secrets\` folder is
Git-ignored. Create the folder if needed:

```powershell
New-Item -ItemType Directory -Force .\secrets
```

Create the key file with a text editor, then save it as UTF-8 without a
byte-order mark. Do not add the key to the repository or paste it into a
command. The `cloud.env` file selects the Cloud Run endpoint. If
`HTTP_TARGET_URL` is
already set in the PowerShell environment, remove that override before running
Compose so `cloud.env` is used:

```powershell
Remove-Item Env:HTTP_TARGET_URL -ErrorAction SilentlyContinue
```

After moving or renaming this folder, recreate its Python virtual environment
if its installed commands still refer to the old path. Existing Docker
containers may also retain bind mounts to the old path; preserve any guest
data before recreating them.

Changing an existing Leda instance from local to cloud mode can recreate its
outer Docker container and erase that guest's filesystem. Back up anything
important first. `docker compose down` also removes the guest filesystems.

## Cloud end-to-end test: two Leda instances with CARLA

This test sends CARLA speed and location readings, plus mock sensor readings,
through two Leda instances to Cloud Run. Run each command from this folder in
its own PowerShell terminal unless noted.

1. Start the CARLA 0.9.16 server from your CARLA installation (normally
   `CarlaUE4.exe`) and leave it running.
2. Start only Leda instances 1 and 2 in cloud mode, then wait until both show
   `healthy`:

   ```powershell
   docker compose --env-file .\cloud.env up -d leda1 leda2
   docker compose ps
   ```

3. Start the Python bridge in a separate terminal. Wait for it to report that
   vehicles 1 and 2 are ready:

   ```powershell
   .\.venv\Scripts\python.exe -u .\bridge.py
   ```

4. Start the mock sensors in another terminal. They connect directly to each
   instance's Kuksa Databroker using the published host ports:

   ```powershell
   .\.venv\Scripts\python.exe -u .\mock_vehicle_sensors.py --car "vehicle 1:15556" --car "vehicle 2:15557"
   ```

5. In a terminal using the Python environment that has the matching CARLA
   package, start the CARLA script:

   ```powershell
   py -3 .\carla_four.py
   ```

   `carla_four.py` creates four CARLA cars, but this test runs only two Leda
   instances. Updates for vehicle IDs 3 and 4 therefore have no matching
   instance and are dropped; IDs 1 and 2 are the ones this test can verify.
6. To check cloud delivery, inspect the Leda-to-HTTP forwarder logs for each
   running instance. An `HTTP 200` response indicates Cloud Run accepted the
   message:

   ```powershell
   docker exec leda_four_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-zenoh-to-http
   docker exec leda_four_2 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-zenoh-to-http
   ```

Stop the CARLA script and mock sensor script with Ctrl+C. Stop the bridge and
CARLA server when finished.

## Cloud end-to-end test: four Leda instances without CARLA

This test runs the mock sensors against all four Leda instances and sends
their signals to Cloud Run. Do not start CARLA or the bridge for this test.
From this folder, start all four instances in cloud mode and wait until all
are `healthy`:

```powershell
docker compose --env-file .\cloud.env up -d
docker compose ps
```

In another terminal, start the mock sensors for all four Kuksa ports:

```powershell
.\.venv\Scripts\python.exe -u .\mock_vehicle_sensors.py --car "vehicle 1:15556" --car "vehicle 2:15557" --car "vehicle 3:15558" --car "vehicle 4:15559"
```

Check Cloud Run acceptance by inspecting `sdv-zenoh-to-http` in each
instance; for example:

```powershell
docker exec leda_four_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-zenoh-to-http
```

Repeat with `leda_four_2`, `leda_four_3`, and `leda_four_4`. `HTTP 200` means
the Cloud Run endpoint accepted a message. Stop the mock sensor script with
Ctrl+C. When finished, `docker compose down` stops and removes all four guest
filesystems.

## Optional local CARLA test

The local receiver test does not send data to Cloud Run. In separate
PowerShell terminals, all starting from this folder:

1. Start the shared receiver and leave its terminal visible:

   ```powershell
   .\.venv\Scripts\python.exe -u .\receiver.py
   ```

2. Start the bridge:

   ```powershell
   .\.venv\Scripts\python.exe -u .\bridge.py
   ```

3. Start all four instances in local-receiver mode:

   ```powershell
   docker compose up -d
   docker compose ps
   ```

   The first boot may take several minutes. Wait for all four to report
   `healthy` and for the bridge to log that each vehicle is ready.

4. With the CARLA server running, use the Python environment that already
   has its matching CARLA package:

   ```powershell
   py -3 .\carla_four.py
   ```

   The CARLA script creates four autopilot cars and reports their fixed IDs.
   It sends speed in km/h and separate latitude and longitude once per second.
   Press Ctrl+C to stop the script and destroy its four cars. The bridge and
   receiver can be started before Leda or CARLA; stop each with Ctrl+C.

The receiver terminal should show `Local telemetry:` messages for all four
IDs and all three CARLA signal paths. To check isolation, stop one instance with
`docker compose stop leda2`, confirm the other IDs continue, then restart it
with `docker compose start leda2` and wait for vehicle 2 to resume. To stop
the four guests while keeping their state, use `docker compose stop`.
`docker compose down` removes the containers and their guest filesystems.

## Configuration and troubleshooting

Set `KUKSA_PORT_1` through `KUKSA_PORT_4` before starting Compose **and** in
the bridge terminal if the default ports conflict. Values must be distinct and
must match in both terminals. Docker reports a port conflict at startup; the
bridge refuses duplicate or invalid port numbers. These ports are published on
Windows loopback only. The original single-signal setup keeps port `55556`.

The shared receiver listens on Windows loopback port `18080`. Each Leda guest
posts to `10.0.2.2:18080`, its QEMU host, where an HTTP relay in that guest's
outer container forwards to `host.docker.internal:18080`. To change the
Windows receiver port, set `HOST_RECEIVER_PORT` in the Compose terminal and
start the receiver with `--port` set to the same value; the guest-to-relay
port stays `18080`. The CARLA bridge listens separately on `127.0.0.1:18081`.

Use `docker compose logs leda1` (or `leda2`, `leda3`, `leda4`) to inspect
startup and relay errors. A receiver must be running to accept updates;
unavailable receiver updates are logged and dropped, not replayed. A healthy
Docker container alone does not guarantee delivery.

The initial test was interrupted during some guests' image imports. If a
restarted test guest reports overlay filesystem errors or fails to bootstrap,
its guest filesystem may need to be recreated. Back up any data you want to
keep first: `docker compose down` removes all four guest filesystems.

The `cloud.env` file sets `HTTP_TARGET_URL` to the Cloud Run endpoint. The
cloud tests above use `--env-file cloud.env`; a `HTTP_TARGET_URL` already set
in the shell takes precedence, so remove that override first. Without the
cloud file or a shell override, the local target remains the default. Do not
put credentials in the URL, which is logged.

Do not switch existing guests by running Compose up without first preserving
their filesystems: a configuration change can recreate the outer containers.
If existing guests are retained instead, their local-mode HTTP forwarders
will reject a mismatched cloud configuration. Plan the transition before
starting the cloud test. A short two-guest CARLA test received HTTP 200
responses from Cloud Run for speed, latitude, and longitude from both guests.
Downstream Pub/Sub and Splunk delivery was not checked, and CARLA reported an
assertion near the end of the first run. A retry again saw an abnormal Python
client exit during cleanup, although CARLA remained responsive. The cause of
these failures remains unknown.

Run the focused tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_four_instances
docker compose config --quiet
```
