# System design

This document describes the intended design, not a claim that every component
is implemented. The [architecture diagram](V2-leda-carla-bridge/architecture.svg) summarizes the
implemented Windows-to-Leda pipeline and marks downstream cloud delivery that
has not been verified.

## Scope and deployment

The next milestone expands the single-vehicle CARLA pipeline to four vehicles
using the x86_64 Leda Docker quickstart image. Docker Compose will start four
quickstart containers; each outer container runs QEMU and a Leda OS instance
with its own Kuksa Databroker and Zenoh router. Each instance sends individual
signal updates to the same HTTP test receiver on the Windows host. After local
testing succeeds and cloud testing is authorized, the pipeline should be
easily switched to the existing Google Cloud Run HTTP endpoint.

The immediate cloud-test stage uses two regular, 2 GiB Leda guests with CARLA
and the host bridge. Testing four guests, including the 1.5 GiB configuration
with CARLA, remains future work; it does not replace the four-vehicle target.
A short two-guest CARLA test produced HTTP 200 responses from Cloud Run for
speed, latitude, and longitude from both guests. Receipt by downstream
Pub/Sub and Splunk was not verified, and CARLA reported an assertion near the
end of the first test. In a retry with a user-started CARLA server, the
Python test client again exited abnormally during cleanup, although CARLA
remained responsive. The cause of these failures is unknown.

The same fixed string vehicle ID identifies a CARLA car and its Leda instance
throughout a run. The planned configurable host TCP ports are:

| Vehicle ID | Leda instance | Kuksa host port |
|---|---|---|
| `1` | 1 | `15556` |
| `2` | 2 | `15557` |
| `3` | 3 | `15558` |
| `4` | 4 | `15559` |

Never dynamically reassign a vehicle to another instance or port. Port
availability must be checked when starting; the separate existing single-signal
test uses host port `55556`.

## Tool versions

These versions describe the current configurations, not a guarantee that
every component is already integrated:

| Component | Version or image | Evidence and scope |
|---|---|---|
| Docker | Desktop 4.100.1, Engine client/server 29.9.3, Compose 5.7.1 | Observed on the current Windows host on 2026-12-02; installed versions are not project pins. |
| Leda quickstart | `ghcr.io/eclipse-leda/leda-distro/leda-quickstart-x86:latest` | Both quickstart Compose files use this unpinned tag. The local image inspected has digest `sha256:b6681073f1e3d02f26e696b2bbd43564b3166ced79ce48daf8d0e608bea488e8` and reports `test-0.1.0-M3-rc`, build `20231120105051`. Another pull of `latest` may differ. |
| Kuksa Databroker | `ghcr.io/eclipse-kuksa/kuksa-databroker:0.6.1` | Replaces the 0.4.1 container in Leda's Kanto manifest during bootstrap; see [Kuksa to Zenoh to HTTP](#kuksa-to-zenoh-to-http). The unmodified Leda image ships `ghcr.io/eclipse/kuksa.val/databroker:0.4.1`. |
| VSS catalog | Loaded by the Databroker | The 0.4.1 broker loads VSS 4.0 (inspected). 0.6.1 returned more entries (1321 vs 910 for `Vehicle.**`); its catalog version and signal inventory are not yet documented. |
| Zenoh | 1.10.1 | Router and Python Zenoh dependency in the single-signal quickstart. |
| Kuksa Python client | 0.6.0 | Single-signal host requirements and the existing telemetry image build; this is not the Databroker version. |
| CARLA | 0.9.16 | Version specified by the separate Windows demo; the CARLA script writes directly to Kuksa (see below). |
| eCAL | 6.1.1 | Python dependency specified by the separate Windows demo; the eCAL + iceoryx bridge is deferred. |

The separate Windows demo pins Zenoh Python 1.6.2, not 1.10.1. The copied
Kuksa-Zenoh provider source and image have their own dependencies; their
resolved versions in the existing image are not yet verified.

## Vehicle data sources and Kuksa

- **Python mock sensors:** Run on the Windows host and write individual tire
  pressures, battery level, and cabin temperature to the vehicle's exposed
  Kuksa port.
- **CARLA and Windows bridge:** One CARLA script spawns four
  autopilot cars, assigns IDs `1` through `4` for the run, and sends each
  vehicle's values once per second as HTTP/JSON to a separate Python bridge
  process on the same Windows host. Cars continue until the developer stops
  the script, regardless of Leda availability. `POST /updates` on Windows
  loopback carries `{"vehicleId": "1", "signals": {"Vehicle.Speed": 32.5}}`:
  the ID is a string and `signals` maps full VSS paths to JSON scalar values.
  Keep this data contract distinct from the transport to ease a
  possible future eCAL + iceoryx replacement. Remote bridge access is future
  work.
- **Windows bridge routing:** Forward each message only to the
  matching vehicle's configured Kuksa port. Write when both that instance's
  Docker startup health check has completed successfully and its Databroker
  is reachable. Start even if no Leda instance is ready and recheck
  disconnected instances every two seconds. Log and drop unavailable,
  malformed, invalid, or unknown-vehicle updates without buffering, queuing,
  or retrying the update; other vehicles must continue independently.
  Docker health and Kuksa connectivity do not guarantee that the downstream
  subscription or HTTP delivery is ready, so startup updates may be lost.
- **CARLA signals:** Position coordinates are separate signals. The script
  converts CARLA's metre-based x/y to latitude/longitude through the map's
  geo-reference and sends `Vehicle.Speed` (km/h) and
  `Vehicle.CurrentLocation.Latitude` / `Longitude`. The separate original
  single-car script writes these directly to Kuksa.
- **Kuksa Databroker:** Provided by Leda; holds the vehicle's registered
  signals and their current values. Signals must be known to the Databroker
  and conform to its model and data types. The goal is to forward new
  compatible signals without changing a per-signal pipeline configuration.
- **Leda's built-in writers are off:** Leda's demo feeders and services
  (`feedercan`, `feedergps`, `seatservice-example`, `hvacservice-example`) write
  signals on their own and would flood the pipeline and mix with values from
  CARLA or local scripts. Bootstrap stops them on every boot, so only signals
  written by the developer's own scripts reach the pipeline. The bridge still
  forwards every signal, so new signal types need no reconfiguration or rebuild.
  Optional, not enabled: setting `KUKSA_SIGNAL_ALLOWLIST` on the Kuksa-to-Zenoh
  bridge to a comma-separated list of VSS paths (for example
  `Vehicle.Speed,Vehicle.CurrentLocation.Latitude`) restricts the pipeline to
  those signals. The default `*` (all signals) is the current behavior.
  Bootstrap does not pass this variable today, so enabling the restriction
  means changing the default in `kuksa_to_zenoh.py` and rebuilding the image,
  or adding the variable to the bridge container's command in bootstrap.

The initial sensor categories are speed, position, individual tire pressures,
battery level, and cabin temperature; these are examples, not a fixed
allowlist. A clean inspection of the configured Databroker's default VSS 4.0
catalog found signals for these categories, including latitude and longitude;
see the [signal inventory](ToolDocumentation/kuksa/leda-quickstart-0.4.1.md)
for exact paths, types, units, and inspection limitations. The exact signals
and types available depend on the Databroker's loaded model and version. The
[VSS datatype specification](https://covesa.github.io/vehicle_signal_specification/rule_set/data_entry/data_types/)
describes signed and unsigned integers, floating-point numbers, booleans,
strings, arrays, and structs. It also notes that binary streams such as camera
video are not directly represented as VSS data values. This broader VSS
specification does not establish that every type or signal is registered in
the current Leda installation.

## Kuksa to Zenoh to HTTP

Use the fewest practical Kanto containers inside Leda: a Zenoh router and one
generically named bridge image (`sdv-signal-bridge`) run as two containers, a
Kuksa-to-Zenoh forwarder and a Zenoh-to-HTTP forwarder. Kuksa is provided by
Leda. No component requires a special four-tire payload or combines sensor
values.

**Databroker version: 0.6.1 (decided).** Through 0.4.1 the broker treats every
signal as `OnChange`, so a repeated identical write is discarded before it is
stored or delivered and neither a subscription nor a timestamp comparison can
see it; the requirement that every real update, including a repeated value,
is forwarded (so a dashboard can tell an idle but working sensor from a failed
pipeline) cannot be met on 0.4.1. Reposting a cached reading is not acceptable
evidence of sensor health. From 0.4.2 sensors and actuators are `Continuous`.
0.6.1 was chosen over 0.7.x because 0.7.0 removed the `sdv.databroker.v1` API
that Leda's own HVAC and seat services and CAN feeder use (they failed against
0.7.2 with gRPC `UNIMPLEMENTED`), whereas 0.6.1 serves it when started with
`--enable-databroker-v1`. 0.6.1 is therefore closer to the behavior of the
original Leda quickstart image: Leda's HVAC and seat services connect to it and
their logs show normal registration and feeding. Bootstrap swaps the broker
container's image and command in `/data/var/containers/manifests/databroker.json`.

**Verified and not verified.** In the tests, writing `7, 7, 8, 8, 8` to a signal
produced exactly five receiver messages with distinct timestamps, and signals
written by Leda's feeders were forwarded without per-signal configuration.
Limitations:

- The HVAC and seat services were only checked through their logs (they
  connect and register or feed datapoints, with no `UNIMPLEMENTED` errors).
  Their actual behavior, such as actuating a seat or HVAC setting, was not
  tested. That is out of scope for this system, which only needs the signal
  pipeline, so testing stopped once the logs showed the clients working.
- The GPS feeder's log was inconclusive.
- The bridge only forwards from Kuksa to Zenoh. Nothing received from Zenoh is
  written to Kuksa, so Zenoh cannot be used to set Kuksa values. The earlier
  provider wrote Zenoh samples back, which loops endlessly on a continuous
  broker.
- Leda's HVAC and seat services use the `sdv.databroker.v1` API while the
  bridge uses `kuksa.val.v1`; the upstream guide advises against mixing API
  versions between providers and clients. Whether the bridge sees writes made
  through `sdv.databroker.v1` (for example by the seat service) was not
  verified.

**Kuksa-to-Zenoh forwarder.** Discovers registered sensors and actuators with
`get_metadata(["Vehicle.**"])` (attributes are static and skipped), rechecks every
30 seconds for signals registered later, and subscribes to current values. It
publishes to the Zenoh key formed from the VSS path with `.` replaced by `/`
(for example `Vehicle/Speed`). The payload is JSON:
`{"value": <typed value>, "timestamp": "<ISO 8601 UTC>"}`. The `timestamp` is the
one the Databroker stored with the update. Stored values that the broker
replays when a subscription starts are not forwarded, and signals with no value
yet are skipped. Values that cannot be sent as JSON, such as NaN, are logged
and dropped.

The HTTP bridge sends one JSON object per update using these exact field names:

```json
{
  "vehicleId": "1",
  "signal": "Vehicle.Speed",
  "value": 32.5,
  "timestamp": "2026-01-01T00:00:00+00:00"
}
```

`vehicleId` is a string, `signal` is the full VSS path, and `value` preserves
the signal's JSON-compatible type: for example, numbers are JSON numbers, not
strings. Position coordinates and tire pressures each have their own signal
and message. Non-JSON numeric values such as NaN or infinity are logged and
dropped, not sent as invalid JSON.

`timestamp` is a UTC ISO 8601 string. In the single-signal pipeline it is the
timestamp the Databroker stored with the update, which the broker applies at
write time when the sensor supplies none. It is therefore not necessarily the
original sensor time, and the clock synchronization needed for meaningful
latency measurements remains open and must be verified.

The shared Windows local receiver validates and accepts the agreed JSON
contract without requiring authentication. The existing single-signal receiver
runs inside its outer Docker container, not on Windows. The four-instance setup
uses an HTTP relay in each outer container: the guest posts to its QEMU host at
`10.0.2.2:18080`, and the relay forwards to the shared Windows loopback
receiver through `host.docker.internal`. Two guests delivered distinct signal
updates to the same receiver; the complete four-vehicle pipeline remains to be
verified.
Cloud Run accepts HTTP POST, not a direct Zenoh
connection. Provide an easy, explicit switch to the cloud endpoint after local
testing; cloud credentials are supplied at runtime using the existing secret
key approach, never embedded in source. The cloud receiver's implementation
must be coordinated with the documented payload contract.

Failed or invalid updates are logged and dropped: no delivery retry or
persistent queue is required for this real-time monitoring milestone. Messages
may arrive out of order; timestamps are available for optional investigation,
but the receiver does not enforce ordering or automatic investigation. The
current local bridge writes messages to container output, inspectable via
`kanto-cm logs`; the destination, retention, and possible central publication
of logs for the new pipeline remain to be investigated.

## Cloud to Splunk

The downstream path is Cloud Run HTTP receiver → Google Cloud Pub/Sub → a
Pub/Sub-to-Splunk bridge → Splunk HTTP Event Collector → Splunk dashboard.
Splunk and its bridge run on another machine. The cloud-side changes needed
for the individual-signal contract remain to be coordinated.

## Current implementation versus target

The [single-signal local test](V2-leda-carla-bridge/leda-single-signal/README.md)
swaps Leda's Databroker to 0.6.1 and runs a Zenoh router plus the two
[bridge](V2-leda-carla-bridge/leda-single-signal/bridge/) containers inside Leda. It implements
automatic signal discovery, typed values, the timestamp field, and delivery of
repeated updates to the local receiver. The HTTP target is switchable through
`HTTP_TARGET_URL`; an `https://` target reads the API key from
`secrets/cloud_api_key`, mounted into the bridge and sent as `X-API-Key`, as in
the earlier quickstart. The four-instance setup has also delivered two
vehicles' CARLA signals to Cloud Run in a short test, subject to the
limitations above. The old sensor provider
image from kuksa-incubation
is no longer used: it listed signals explicitly and wrote Zenoh values back to
Kuksa. Subscribing to a Kuksa wildcard directly, rather than polling metadata
every 30 seconds, was not investigated.

The earlier [quickstart tire-pressure pipeline](leda-quickstart/README.md)
was verified locally with four aggregated tire values and a timestamp. It is
historical prior art, not the target generic pipeline. Downstream cloud
delivery and full four-vehicle verification remain future work. The original CARLA script
([myTrafficExample.py](carla/myTrafficExample.py)) spawns one car and writes
speed and position directly to Kuksa; its values were confirmed to reach the
pipeline. The separate [four-instance setup](V2-leda-carla-bridge/leda-four-instances/README.md)
implements Compose, a four-car script, the Windows bridge, and the shared
receiver. Two Leda guests delivered correctly labeled speed and location
updates to the receiver, and four real CARLA cars were spawned and cleaned up
while one guest received CARLA values. Running all four guests together
through acceptance remains unverified because of host memory pressure.

Initial multi-vehicle acceptance is to inspect the shared receiver logs for
correctly labeled speed and location signals from all four cars. Also verify
that stopping one Leda instance does not interrupt the others and that its
updates resume after restart. Measuring end-to-end latency and testing faster
update rates are future work.
