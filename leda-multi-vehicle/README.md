# Two-vehicle Leda setup

This folder is a separate copy of `../leda-quickstart`, extended to run two
simulated vehicles (IDs `"3"` and `"4"`), each in its own Eclipse Leda, sending
tire pressure and EV sensor readings one at a time, a generic signal, and
`run_pipeline.py`. The original
quickstart in `../leda-quickstart` is unchanged; the older Leda implementation
remains in `../leda`.
Run the commands below from this folder in PowerShell.

| Vehicle | Compose service | Container | Vehicle ID | Kuksa host port |
|---|---|---|---|---|
| 1 | `leda_car_1` | `leda_1` | `3` | 55555 |
| 2 | `leda_car_2` | `leda_2` | `4` | 55655 |

Every message carries its `vehicleId`, so the dashboard keeps each vehicle
apart. Each Leda VM uses 2 GB of memory and 4 CPU cores, so two vehicles need
about 5 GB available to Docker (Docker Desktop > Settings > Resources). On
Apple silicon the x86 VMs are emulated and boot slowly; start one with
`--vehicles 1` or `docker compose up -d leda_car_1`. More vehicles can be added
to `compose.yaml` the same way (new service, container name, VEHICLE_ID and port).
The commands below use `leda_1` / `leda_car_1`; swap the number for another vehicle.

Each Compose service starts the original quickstart entrypoint, a local HTTP
test receiver, and `scripts/bootstrap-leda.sh`. Bootstrap waits for Leda and
Kanto, imports the Zenoh router and telemetry image archives into Leda,
and starts four host-networked Kanto containers: `zenoh-router`,
`sdv-sensor-connector`, `sdv-signal-connector` (see "Single generic signal"),
and `sdv-http-bridge`. The bridge posts to the configured
Google Cloud Run receiver. The local HTTP receiver also starts, but the cloud
bridge does not send telemetry to it.

The sensor mock (`mock_vehicle_sensors.py`) runs on the host and writes to each
vehicle's Kuksa through its host port.

## One command

`run_pipeline.py` does the steps below: it builds the image archives if
they're missing or the code changed, starts the vehicles, waits for every
bootstrap, runs the sensors, and prints what arrives. Install the Python packages once with
`pip install -r requirements.txt`, then:

```
python run_pipeline.py --sensors               # both vehicles, tires + EV sensors, local receiver
python run_pipeline.py --sensors --vehicles 1  # only vehicle 3
python run_pipeline.py --sensors --cloud       # Cloud Run, needs secrets/cloud_api_key
python run_pipeline.py                         # the single generic signal instead
# --tires is the same as --sensors
python run_pipeline.py --stop                # shut every vehicle down
```

One mock sensor feeds both vehicles in turn, and each received line shows its
vehicle ID (`[vehicle 4] received {...}`). Ctrl+C stops the sensors and leaves Leda running, so
the next run skips the boot. Switching between local and `--cloud` recreates
the vehicles, which means a full boot again. If a Kuksa port is taken, the
script picks a free port nearby. `--signal` picks a different VSS signal.

## Prepare image archives

The two `images/*.tar` archives are local generated inputs and are ignored by
Git. They have been copied to this folder on the current machine. On a fresh
clone, recreate them with:

```powershell
New-Item -ItemType Directory -Force images
docker pull --platform linux/amd64 eclipse/zenoh:1.10.1
docker image save --platform linux/amd64 --output images\zenoh-1.10.1.tar eclipse/zenoh:1.10.1
docker build --platform linux/amd64 -f Dockerfile.telemetry -t sdv-telemetry:tire-v1 .
docker image save --platform linux/amd64 --output images\sdv-telemetry-tire-v1.tar sdv-telemetry:tire-v1
```

Rebuild and export the telemetry image whenever its Python source changes.
`docker compose up` does not build or export these images. Updating an image
under the same tag does not replace existing inner Kanto containers; explicitly
manage those containers or use a fresh outer container after backing up guest
data.

## Cloud API key

Place the Cloud Run API key as a single line in `secrets/cloud_api_key`. An
empty file is provided locally; it and the entire `secrets` directory are
ignored by Git. On a fresh clone, create the directory and file yourself.
Do not paste the key into source, logs, chat, or shell history. Git ignore
does not protect a file that has already been tracked or force-added.

The bootstrap copies the file into `/run/sdv-secrets` in Leda with mode 0600
and mounts that directory into the Kanto HTTP bridge. The bridge reads the key
at startup; the key is not embedded in its Kanto command. The key is also in
the bridge process environment and can be accessed by privileged processes.
The host file, the mounted folder, and guest copies are accessible to software
with appropriate account or root permissions; this is not a guarantee of
isolation from an assistant running under your Windows account.

On an existing Leda instance the old `sdv-http-bridge` has a different command
and no secret mount. Bootstrap refuses to replace it automatically. After
backing up guest data, use a fresh outer container, or explicitly stop and
remove only the old `sdv-http-bridge` with Kanto before rerunning bootstrap.
On the next bootstrap, key changes are copied into Leda; restart the bridge
to load a changed key. An already-running bridge will not reload it.

## Start and inspect

`../leda-quickstart` and this folder use the same container name (`leda_1`)
and host ports, so they cannot run at the same time; stop one with
`docker compose down` in its folder before starting the other. Do not remove or recreate your
existing container until you have backed up any guest data you need.

```powershell
docker compose up -d
docker compose ps
docker compose logs -f leda_car_1
```

Healthy means bootstrap completed and the local receiver is running; it does
not prove end-to-end telemetry delivery. Errors appear in the logs. Leda may
take several minutes to boot. To inspect the inner containers:

```powershell
docker exec leda_1 ssh -p 2222 root@127.0.0.1 kanto-cm list
docker exec leda_1 ssh -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-sensor-connector
docker exec leda_1 ssh -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-http-bridge
```

Install the requirements in a Windows virtual environment, then run the
sensor; one run can feed both vehicles, each on its own Kuksa port:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\mock_vehicle_sensors.py --car "vehicle 3:55555" --car "vehicle 4:55655"
```

Inspect the bridge's Kanto logs for successful HTTP responses or explicit
errors. Cloud delivery requires a valid API key.

Each reading is published as soon as it arrives, as its own message on
`sdv/<vehicle-id>/sensor`, tagged with its vehicle's ID (`"3"` or `"4"`). This
is the same format as the connector on the `feature/splunk-dashboard` branch,
so these vehicles show up on the dashboard next to vehicle `"1"`:

```json
{"vehicleId": "3", "timestamp": "...", "signal": "front_left_tire_kpa", "value": 230}
```

| Signal | VSS path | Unit |
|---|---|---|
| `front_left_tire_kpa` | `Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure` | kPa |
| `front_right_tire_kpa` | `Vehicle.Chassis.Axle.Row1.Wheel.Right.Tire.Pressure` | kPa |
| `rear_left_tire_kpa` | `Vehicle.Chassis.Axle.Row2.Wheel.Left.Tire.Pressure` | kPa |
| `rear_right_tire_kpa` | `Vehicle.Chassis.Axle.Row2.Wheel.Right.Tire.Pressure` | kPa |
| `battery_charge_pct` | `Vehicle.Powertrain.TractionBattery.StateOfCharge.Displayed` | % |
| `cabin_temp_c` | `Vehicle.Cabin.HVAC.AmbientAirTemperature` | °C |
| `brake_fluid_front_left_pct` | `Vehicle.Chassis.Axle.Row1.Wheel.Left.Brake.FluidLevel` | % |
| `washer_fluid_pct` | `Vehicle.Body.Windshield.Front.WasherFluid.Level` | % |

Leda's Kuksa knows all eight paths, and nothing else in Leda writes the four EV
signals. The connector subscribes only to paths the vehicle's Kuksa knows, so
one unsupported signal doesn't stop the others.

Readings may arrive one at a time or late. The dashboard should keep the latest
value of each signal per `vehicleId` (for example
`stats latest(value) by vehicleId, signal` in Splunk), so a late reading updates
only its own vehicle and vehicles never mix. The mock sends each signal on its
own random schedule (every 2-6 s, sometimes 8-12 s late); pass `--together` to
send every signal once a second.

The quickstart VM filesystem lives inside its outer container: deleting or
recreating that container discards guest changes unless storage is separately
persisted. Bootstrap stages the images again in a new container.

## Single generic signal

`generic_signal.py` carries one signal of any VSS path through the same
Kuksa -> Zenoh path, to show the pipeline is not specific to the sensor mock.
It uses the same `signal`/`value` shape, with the full VSS path as the signal
name:

```json
{"vehicleId": "3", "timestamp": "...", "signal": "Vehicle.Speed", "value": 51.07}
```

The Zenoh key is `sdv/<vehicle-id>/<signal>`, with dots replaced by
underscores so the path stays one key level (`sdv/3/vehicle_speed`).

Bootstrap starts it as a fourth Kanto container, `sdv-signal-connector`,
carrying the VSS path in `SDV_SIGNAL` (default `Vehicle.Exterior.AirTemperature`). The HTTP
bridge already forwards every `sdv/**` key, so the reading reaches the same
HTTP target as tire pressure. Rebuild and export the telemetry image first
(see above), since it now includes `generic_signal.py`.

Feed the signal from the host, like the tire sensor:

```powershell
.\.venv\Scripts\python.exe .\generic_signal.py feed --port 55555 --signal Vehicle.Exterior.AirTemperature
docker exec leda_1 ssh -p 2222 root@127.0.0.1 kanto-cm logs --tail 20 --name sdv-signal-connector
```

Any VSS path in the databroker's catalogue works, but pick one nothing else
writes. Leda's own `feedercan` example container replays CAN data into
`Vehicle.Speed`, so that signal shows its values mixed with yours; the
default outside air temperature is not written by anything else. Set `SDV_SIGNAL` in
`compose.yaml` to change it; an existing `sdv-signal-connector` with a
different signal is not replaced automatically.

To test without the cloud, set `SDV_HTTP_URL` to `http://10.0.2.2:18080`,
the local receiver in the outer container. The default is Cloud Run. The
bootstrap still needs a non-empty `secrets/cloud_api_key`; the local receiver
ignores it.

Tested in the Docker quickstart with `SDV_HTTP_URL=http://10.0.2.2:18080`:
the feeder's values (21.74, 23.32, 21.78) went through Kuksa,
`sdv-signal-connector`, Zenoh and `sdv-http-bridge`, and the local receiver
logged them unchanged, for example
`{"vehicleId": "3", ..., "signal": "Vehicle.Exterior.AirTemperature", "value": 23.32}`.

