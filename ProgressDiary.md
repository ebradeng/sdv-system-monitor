# Progress diary

## Table of contents

- [Development assistance skills](#development-assistance-skills)
- [Generic single-signal pipeline](#generic-single-signal-pipeline)
- [CARLA integration](#carla-integration)
- [Four-vehicle design](#four-vehicle-design)
## Development assistance skills

### 2026-12-02: Recording progress and explaining technical concepts

- Discussed recording major development stages, changes, and decisions so
  future conversations can use their context, and explaining technical ideas in
  language understandable to non-specialists.
- Added the `progress-diary` and `explain-domain-knowledge` skills under
  `.github/skills/`. The diary skill records major changes and decisions,
  checks their rationale against `SystemDesign.md`, and reports diary updates
  to the user. The communication skill favors clear language while preserving
  technical accuracy.
- These skills support project communication and history; they do not change
  the intended system design.

### 2026-12-02: Distinguishing decision rationales

- The user requested that design and implementation decision records identify
  whether each rationale came from the human developer or the agent, and
  whether their rationales agree or conflict.
- The agent updated the `progress-diary` skill to record attribution and
  agreement or disagreement, and to mark unstated or unconfirmed reasons as
  unknown. The agent's reason was to preserve whose reasoning was recorded
  without assuming agreement. The user's reason for the request was not stated,
  so agreement on that rationale is unknown.
- This changes how development history is recorded, not the intended system
  design.

## Generic single-signal pipeline

### 2026-12-02: Agreeing on the target design

- The human developer chose to replace the tire-specific aggregation with a
  generic Kuksa-to-Zenoh-to-HTTP pipeline. Each current sensor update should
  produce an individual JSON object with `vehicleId`, the full VSS path in
  `signal`, a typed `value`, and `timestamp`. The design favors few Kanto
  containers and a generically named bridge image.
- The human developer explained that repeated unchanged readings are needed
  to distinguish a working stationary sensor from a failed pipeline. Failed
  deliveries and invalid JSON numbers should be logged and dropped without
  retries or a queue, because the goal is simple real-time monitoring rather
  than historical replay. The agent identified that cached re-sends cannot
  prove sensor liveness; this agrees with the stated monitoring goal.
- Local JSON testing comes before cloud testing, with an explicit switch and
  runtime secret for the existing cloud endpoint. CARLA is planned to supply
  speed and position; Windows mocks are planned for individual tire
  pressures, battery level, and cabin temperature.
- The agent examined the supplied provider setup PDF and modified Rust source,
  confirmed that the provider subscribes to explicitly configured paths, and
  explained why changing that list to `Vehicle/**` alone is not sufficient.
  The earlier tire connector did send a generated timestamp, but not the
  original sensor timestamp. The human developer approved updating
  [SystemDesign.md](SystemDesign.md); timestamp provenance and latency
  measurement remain open.

### 2026-12-02: Investigating Leda signals and tool versions

- The agent inspected a clean, isolated copy of the locally available Leda
  quickstart image and its configured Kuksa Databroker 0.4.1 with the default
  VSS 4.0 catalog. A metadata query found 910 entries, including 379 sensors
  and paths for the proposed sensor categories. Geographic latitude and
  longitude exist; mapping CARLA's local coordinates remains open.
- A controlled speed test wrote `29.0`, `29.0`, and `30.0`; the V1
  current-value subscription did not deliver the second `29.0`. This conflicts
  with the approved repeated-update requirement. A newer broker is a possible
  approach based on upstream documentation, but compatibility and behavior
  have not been verified or approved as an implementation decision.
- The agent documented the findings and inspection limitations in
  [the Kuksa signal inventory](ToolDocumentation/kuksa/leda-quickstart-0.4.1.md)
  and recorded configured tool versions in [SystemDesign.md](SystemDesign.md).
  The human developer requested the version record; the reason for choosing
  its location was the agent's, and agreement on that location's rationale is
  not stated.
- No generic pipeline implementation or provider rebuild was performed. The
  existing Leda instance remained stopped. Signal discovery, preserving real
  repeated updates, the timestamp source, logging destination, cloud switch,
  and end-to-end testing remain future work. The human developer deferred
  updating the architecture diagram.

### 2026-12-02: Spike test of repeated updates on Databroker 0.4.1 and 0.7.2

**Why the tests were run.** The approved design requires every real sensor
update, including an unchanged value, to be forwarded so the dashboard can tell
a stationary but working sensor from a failed pipeline. The earlier 0.4.1 test
showed the subscription dropping repeats. The human developer asked whether a
newer broker would fix this, how it would be installed in Leda, and what the
alternatives were, and then asked the agent to run a short spike before
deciding. The human developer also proposed an alternative (option A): compare
each current value with the previous one and, if equal, check timestamps rather
than polling periodically, possibly relying on the existing broker's handling
of same-value writes. Both options were to be judged from evidence, not
upstream documentation alone. The agent's reason for the control run on 0.4.1
was to confirm that the test itself detects the problem.

**What was run (on the Windows host in Docker, not inside Leda).** Each broker
ran as a container with `--insecure --address 0.0.0.0`; a Python 3.11 container
with `kuksa-client==0.6.0` subscribed to `Vehicle.Speed` and wrote `29.0, 29.0,
30.0, 30.0`, reading the stored value and timestamp after each write. The
script was a temporary file in the session folder and is not in the repository.
Containers and network were removed afterwards.

| Broker | Subscription received | Stored timestamp on a same-value write |
|---|---|---|
| 0.4.1 (control) | `29.0, 30.0` | unchanged |
| 0.7.2 | `29.0, 29.0, 30.0, 30.0` | new on every write |

**Results and decisions.**
- Databroker 0.7.2 delivers every repeated write to a `kuksa.val.v1`
  subscription. This meets the requirement in this host-only test.
- Option A does not work on 0.4.1: the old broker discards a same-value write
  without updating the timestamp, so there is nothing to compare. It was not
  adopted. The human developer's reason (avoid missing updates between polls)
  is sound; the agent's finding about the broker's behaviour is why it fails.
- 0.7.2 rejects `--enable-databroker-v1`, so `sdv.databroker.v1` is gone, and
  its image loads `vss_release_6.0.json`, not 4.0. Leda components that use the
  removed API, and the signal inventory in
  [the Kuksa signal inventory](ToolDocumentation/kuksa/leda-quickstart-0.4.1.md),
  need re-checking. Neither was examined yet.
- Not verified: the Rust provider's subscription, the broker inside the Leda
  guest, intermediate versions (0.4.2 to 0.6.x), and which timestamp is used
  when a sensor supplies none.
- Decision so far: the human developer chose to test whether 0.7.2 can run
  inside Leda with the full Kanto container pipeline, and to explore 0.6.x only
  if it cannot. Adopting a version is not yet decided, and
  [SystemDesign.md](SystemDesign.md) is unchanged.

### 2026-12-02: Testing Databroker 0.7.2 inside a fresh Leda guest

**Why.** The host-only spike showed 0.7.2 delivers repeats, but it did not show
that the broker can run in the Leda guest or that the Kanto pipeline (broker
port, provider, Zenoh router, HTTP bridge, receiver) still works. The human
developer asked for that test, and for 0.6.x to be explored only if 0.7.2
cannot work.

**What was run.** A new, separately named Leda container (`leda_spike_1`) was
booted from the existing single-signal files; the older `leda_single_signal_1`
guest and the repository's `compose.yaml` were not touched. The 0.7.2 image
was saved to the git-ignored `leda-single-signal/images/` folder, imported
into Kanto's containerd namespace, and the guest's `databroker.json` manifest
was backed up and edited (new image, `--insecure --address 0.0.0.0`, which
0.4.1 did not need). The temporary compose file, test scripts and a throwaway
publisher stayed in the session folder or the guest, not in the repository.
The guest was stopped afterwards.

**Results.**
- Baseline, 0.4.1: writes `29, 29, 30, 30` reached the receiver as `29, 30`
  (repeats dropped), once the other Leda writers were stopped.
- 0.7.2 broker: starts from the edited manifest through Kanto's auto-deployer
  and accepts writes through the forwarded port, with a new timestamp on every
  write. The deployer created it but it started only after a delay.
- 0.7.2 with the existing provider: **fails.** Four writes produced about 1,600
  receiver messages at roughly 90 per second until the provider was stopped.
  The cause is in the provider's design, per the upstream source in the
  repository: it publishes each Kuksa value to Zenoh `Vehicle/<path>` with a
  `currentValue` attachment and also subscribes to `Vehicle/**` and writes any
  such sample back to Kuksa. A continuous broker notifies on every write-back,
  so the cycle never ends; on 0.4.1 the identical write-back was discarded,
  which hid the problem. The deployed sensors image is a modified build whose
  source is not in the repository, so this is inferred from the upstream code
  plus the observed behaviour (writes stopped when the provider stopped).
  The same mechanism probably explains the unexplained stream of speed
  values seen on 0.4.1 when other Leda writers were active; that is unverified.
- The provider also did not reconnect after the broker was replaced and had to
  be restarted.
- 0.7.2 with a throwaway Kuksa-to-Zenoh publisher that never writes back:
  writes `41, 41, 42, 42, 42` reached the receiver as five messages. The
  broker, port mapping, Zenoh router, HTTP bridge and receiver therefore work
  on 0.7.2. Values arrive as text such as `41.0`, not `41`, unlike 0.4.1.
- Leda's own broker clients (seat service, HVAC service, CAN feeder) fail
  against 0.7.2 with gRPC `UNIMPLEMENTED`, consistent with the removed
  `sdv.databroker.v1` API. The GPS feeder result was inconclusive.

**Open and not decided.** The agent's view is that 0.7.2 can work only with a
provider that does not write its own published values back; the human
developer has not yet chosen between rebuilding the provider, replacing it with
the generic bridge the design already calls for, or trying 0.6.x. Whether 0.6.x
keeps `sdv.databroker.v1` and avoids the Leda client failures is untested.
[SystemDesign.md](SystemDesign.md) is unchanged.


### 2026-12-02 - Databroker 0.6.1 as the candidate for repeated updates

**Discussed.** The human developer asked for a version that keeps Leda's HVAC
and seat services working, and asked to check documentation before trying
anything. A new provider image is acceptable if it forwards Kuksa to Zenoh.

**Documentation check (agent).** The 0.7.0 release notes say it removes the
deprecated `sdv.v1` API. The 0.6.0 and 0.6.1 user guides list
`sdv.databroker.v1` as available but disabled by default, enabled with
`--enable-databroker-v1`. Continuous sensors apply from 0.4.2. The repo's HVAC
service imports `sdv.databroker.v1.collector_pb2`.

**Tested.** A fresh guest `leda_spike_1` with the databroker manifest changed to
`ghcr.io/eclipse-kuksa/kuksa-databroker:0.6.1`, command
`--insecure --address 0.0.0.0 --enable-databroker-v1`:
- Seat service feeds the broker, HVAC service connects and registers its
  datapoints, and the CAN feeder registers its signals. No `UNIMPLEMENTED`
  errors, unlike 0.7.2. The GPS feeder log was not conclusive.
- With a throwaway write-only Kuksa to Zenoh publisher and the other writers
  stopped, writing `41, 41, 42, 42, 42` produced exactly 5 receiver messages,
  with a new stored timestamp for each write.

**Limitations.** The existing provider was not retested on 0.6.1; it is
expected to loop as on 0.7.2. HVAC and seat were checked from their logs only,
not through their actuator behaviour. The bridge payload still has string values
and no timestamp. No version decision has been recorded, and
[SystemDesign.md](SystemDesign.md) is unchanged. The human developer's
agreement with 0.6.1 is not yet stated.


### 2026-12-02 - Decision: Databroker 0.6.1 and a generic one-way bridge image

**Decided (human developer and agent agree).** Use Databroker 0.6.1 and build a
new provider image. The human developer's stated reasons: 0.6.1 keeps
`sdv.databroker.v1`, so the existing HVAC and seat services are not broken, and
it is closer to the behavior of the original Leda quickstart image because
Leda's HVAC connects to it and its logs read normally. The agent's reasons add
that it delivers repeated updates (continuous sensors), whereas 0.4.1 cannot
and 0.7.x removed `sdv.databroker.v1`. The human developer stated that testing
the real HVAC and seat behavior is out of scope, which is why testing stopped
once the logs showed the clients working. These limits are recorded in
[SystemDesign.md](SystemDesign.md), which was updated.

**Implemented (agent).** In `leda-single-signal/`:
- `bridge/`: new image `sdv-signal-bridge:0.1` with `kuksa_to_zenoh.py`
  (discovers all sensors and actuators, subscribes, publishes JSON
  `{value, timestamp}` to `Vehicle/<path>`; read-only toward Kuksa; skips
  attributes, unset signals, and values replayed at subscribe) and
  `zenoh_to_http.py` (posts the agreed JSON contract with typed values and
  the broker timestamp), plus `test_bridge.py` (5 unit tests, passing).
- `scripts/bootstrap-leda.sh`: imports the 0.6.1 and bridge images, rewrites the
  databroker manifest (image and `--enable-databroker-v1`), restarts Leda's
  clients, removes the old looping provider, and starts the two bridge
  containers. `compose.yaml` gains `HTTP_TARGET_URL`. `README.md` rewritten.
- Removed the old `signal_to_http.py`, its test, and `provider-config.json5`.
  Also updated the 0.6.1 note in `ToolDocumentation/kuksa/leda-quickstart-0.4.1.md`.

**Verified.** From a freshly created guest via `docker compose up -d`: bootstrap
swapped the broker automatically; HVAC and seat logs show connection without
`UNIMPLEMENTED`; writing `7, 7, 8, 8, 8` produced exactly five receiver messages
with distinct timestamps and integer values; Leda feeder signals (speed, engine
load, park lock) were forwarded with their JSON types, with no feedback loop.

**Not verified or open.** HVAC and seat behavior (out of scope); GPS feeder log
inconclusive; seat service writes through `sdv.databroker.v1` were not shown to
reach the bridge; cloud delivery and authentication; whether the timestamp
should be the broker's or the sensor's; wildcard subscription instead of
30-second metadata polling. The earlier test guest was discarded when the
guest was recreated (compose matched it by service).


### 2026-12-02 - Washer fluid check, cloud mode and run instructions

**Requested by the human developer.** Check whether washer fluid is an
acceptable signal, document how to run the local test and switch to the cloud
test, and stop the guest so they can test `docker compose up` themselves.

**Washer fluid (agent).** On a standalone Databroker 0.6.1, four sensor signals
exist: `Vehicle.Body.Windshield.{Front,Rear}.WasherFluid.Level` (unsigned 8-bit,
percent) and `...WasherFluid.IsLevelLow` (boolean). Writes through the real
bridge scripts (local broker, Zenoh router, receiver) arrived as
`80, 80, 79` and `false, false, true`, repeats included, with their JSON types.
`Level` is an integer, so a written `79.5` arrived as `79`.
That test was not run inside Leda; the guest was stopped first.

**Implemented (agent).** The bridge reads an optional API key file
(`SDV_API_KEY_FILE`) and sends it as `X-API-Key`; bootstrap treats an `https://`
`HTTP_TARGET_URL` as cloud mode, requires `secrets/cloud_api_key`, copies it into
the guest and mounts it, mirroring the earlier quickstart. `secrets/` is
git-ignored. The image archive was rebuilt, and a unit test was added. The
README now has "Run the local test" and "Switch to the cloud test" sections.
`SystemDesign.md` was updated to match.

**Not verified.** Cloud mode was not run against Cloud Run (no key was used and
cloud testing needs authorization), and the cloud-mode bootstrap path was only
syntax-checked. The cloud receiver's handling of the per-signal contract is
still to be coordinated. The guest `leda_single_signal_1` was stopped.


## CARLA integration

### 2026-12-02 - CARLA writes directly to Kuksa; feeders stopped

**Decided (human developer; agent implemented).** Put the eCAL + iceoryx
bridge on the back burner "for the sake of time" and have the CARLA script
write straight to the exposed Kuksa port of leda-single-signal (host `55556`).
The reason is the human developer's (time). The agent's view of the
alternative was not asked for; whether the bridge will be revived is open.

**Implemented (agent).**
- `carla/myTrafficExample.py`: spawns one autopilot car and, once a second,
  writes `Vehicle.Speed` (km/h), `Vehicle.CurrentLocation.Latitude` and
  `Longitude` with `kuksa-client`. The agent chose to convert CARLA's metre
  x/y to degrees through `transform_to_geolocation`, because latitude and
  longitude are bounded degree signals; the human developer asked for "position
  x and position y" and did not state a view on this mapping.
- Bridge traffic: Leda's feeders (`feedercan`, `feedergps`) were writing
  `Vehicle.Speed`, `Vehicle.OBD.EngineLoad` and
  `Vehicle.Powertrain.Transmission.IsParkLockEngaged` continuously, so the
  pipeline would flood the HTTP (and eventually cloud) endpoint. I first added
  a signal allowlist to `bridge/kuksa_to_zenoh.py`. The human developer then
  asked to keep the pipeline open to any signal and instead switch the feeders
  off, so that later signal types need no reconfiguration or rebuild. Final
  state: allowlist default is `*` (everything forwarded);
  `scripts/bootstrap-leda.sh` stops `feedercan`, `feedergps`,
  `seatservice-example` and `hvacservice-example` on every boot; the allowlist
  remains as an optional restriction via `KUKSA_SIGNAL_ALLOWLIST`. Two
  allowlist unit tests were added (8 tests, passing).
- `SystemDesign.md` and the leda-single-signal `README.md` were updated.

**Verified.** The human developer confirmed the CARLA script's values reach
the pipeline. After the final rebuild there were 0 `Local telemetry` lines in
a quiet minute with no scripts running.

**Not verified or open.** The x/y to latitude/longitude mapping against a
running simulation beyond the user's confirmation; `node-red-example` is still
running and was not shown to write nothing beyond that quiet minute;
`mock_speed.py` and CARLA would interleave on `Vehicle.Speed` if run together;
custom signals outside the loaded VSS catalog are not supported.

## Four-vehicle design

### 2026-12-02 - Approving the host bridge and shared receiver

**Decided, not implemented.** The human developer approved four Compose Leda
instances, one four-car CARLA script, and a separate Windows HTTP/JSON bridge
that routes fixed vehicle IDs `1`-`4` only to their corresponding Kuksa
instances on host ports `15556`-`15559`. Each Leda instance will send its
per-signal HTTP messages to one shared Windows test receiver. Docker startup
health and Kuksa connectivity are both required before forwarding; retry
disconnected instances every two seconds, while logging and dropping updates
without buffering or retrying them. Other vehicles must continue independently.
The one-second CARLA rate and existing HTTP payload and Kuksa timestamp are
retained; messages may arrive out of order. See
[SystemDesign.md](SystemDesign.md) for the full intended design.

**Reasons and attribution.** The human developer proposed the bridge for
extensibility and fixed one-to-one routing because the CARLA cars represent
the corresponding Leda vehicles. Dropping unavailable updates keeps the
real-time dashboard pipeline simple rather than recording history. The agent
recommended HTTP/JSON for a simple initial transport, keeping the data contract
separate to ease a possible future eCAL transition, and waiting for Docker
health as well as Kuksa connectivity to avoid writing during broker replacement
and startup. The human developer approved those choices; agreement with each
of the agent's stated reasons was not separately confirmed.

**Investigation and open work.** The agent observed no listeners, excluded
ranges, or running Docker publications on the proposed Kuksa ports; this is a
point-in-time check, not a reservation. The existing receiver runs in the outer
container, so reaching a shared receiver on Windows from each nested guest
requires verification. Initial acceptance is correctly labeled speed and
location signals from all four cars in shared receiver logs; outage isolation
and recovery also need testing. Measuring latency, trying faster update rates,
remote bridge access, and investigating eCAL + iceoryx are future work. No
implementation or multi-vehicle test was performed.

### 2026-12-02 - Implementing the separate four-instance setup

**Implemented (agent, at the human developer's request).** Added
[leda-four-instances](V2-leda-carla-bridge/leda-four-instances/README.md) beside the unchanged
single-instance setup. It has Compose services for four fixed IDs and ports,
a four-car CARLA sender, a Windows HTTP-to-Kuksa bridge, and a shared
Windows receiver. The bootstrap was copied from the working example, while
its image archives are mounted read-only from that example. The guest posts
through a relay in its outer container to the Windows loopback receiver.
HTTP/JSON message fields and the relay route are documented in
[SystemDesign.md](SystemDesign.md).

**Verified.** Seven focused tests passed, including fixed routing, health
and recovery, malformed updates, unavailable-vehicle isolation, and four-car
cleanup. Compose configuration validated. A real guest-to-Windows HTTP path
worked; two Leda guests independently delivered distinct speed, latitude,
and longitude values with the correct IDs to the shared receiver. Vehicle 1
continued while vehicle 2 was unavailable and starting, and vehicle 2
delivered again after restart. A bounded CARLA run spawned and cleaned up
four real cars; CARLA vehicle 1 values reached the receiver while the other
three Leda guests were stopped.

**Limitations.** Four guests initially booted simultaneously, but host memory
became very constrained alongside the running CARLA server, so the agent
stopped three guests and completed the integration checks with at most two.
The first boot was interrupted during image import in some test guests;
the second guest reported overlay filesystem errors after its restart even
though its tested pipeline worked. All four test containers and host helper
processes were stopped afterward. Four-vehicle end-to-end acceptance, all
four-guest failure/recovery, and Cloud Run remain unverified. The agent chose
the relay to cross the QEMU and Docker networking layers; the human
developer's view of that implementation choice is not separately stated.

### 2026-12-02 - Investigating Kiri for host memory pressure

The human developer asked whether Kiri could replace Docker Desktop for the
four-Leda deployment and reduce Windows host memory use. The agent reviewed
the [Kiri Windows documentation](https://docs.runkiri.com/windows/),
[Compose support](https://docs.runkiri.com/docker/compose/), and
[benchmarks](https://docs.runkiri.com/benchmarks/), and inspected this
deployment's Compose and bridge configuration. Kiri's Windows engine runs
in WSL 2 and is beta; the published detailed benchmark is on a Mac, not this
Windows workload. The current Docker engine also reports a WSL 2 kernel.

Kiri documents Compose, health checks, bind mounts, port binding, and
`host.docker.internal`, but compatibility with the nested Leda/QEMU pipeline
has not been tested. A [Kiri 0.3.0 issue](https://github.com/libracoder/kiri/issues/1136)
reports that `--ipc host` is ignored; the current Compose file requests
`ipc: host`, and its importance to this workload is not yet established.
The host bridge also invokes plain `docker inspect`, so it must target the
same engine as the Leda containers in any comparison.

The four guests still require their own Leda/QEMU resources if the outer
runtime changes. No workload-specific Windows memory comparison was found,
and Kiri was not installed or tested. No design decision or implementation
change was made; a controlled comparison and examination of per-guest memory
remain possible future work.

### 2026-12-02 - Four Leda guests without CARLA

At the human developer's request, the agent restarted the four existing Leda
containers together after CARLA was closed, without the CARLA-to-Kuksa
bridge. Before startup, Windows reported 17.99 GiB of available physical
memory. All four containers reached Docker's healthy status, and each
published Kuksa TCP port accepted connections for more than three minutes.
The lowest sampled available physical memory was 4.26 GiB, close to the
agreed 4 GiB stop threshold; the lowest sampled commit headroom was 9.15 GiB.
One Docker stats sample showed 2.18, 2.69, 2.80, and 2.81 GiB for containers
1 through 4 respectively. These are point-in-time figures, not a proof of
long-term capacity or of capacity with CARLA running.

All four were stopped afterward, as requested, without removing their
containers or filesystems. Docker reported exit code 137 for each after the
20-second stop timeout, and reported none as OOM-killed. Guest 2 again logged
an overlayfs error; guests 3 and 4 logged JSON decoding errors during
bootstrap, although all four later reported bootstrap completion and healthy.
These warnings need further investigation. No signal traffic, receiver
delivery, or four-vehicle end-to-end behavior was tested.

### 2026-12-02 - Discussing and testing reduced guest memory

The human developer asked about obtaining a four-Leda demo: splitting guests
across two machines on a local or remote network, or freeing host memory by
closing background applications. The agent explained that a two-machine
deployment is possible but requires changes to the current local-only bridge,
health checks, and receiver route; secure networking and the fixed vehicle
IDs must be preserved. Neither a distributed design nor a memory-management
change was decided. The human then requested a lower-memory guest test and
investigation of the existing filesystem warning and forced shutdown, noting
that host load might be a cause.

The agent tested separate temporary containers with QEMU configured for
1.5 GiB per guest rather than the image's 2 GiB; the existing deployment and
guest filesystems were not replaced. One fresh guest on the Compose network
and then two guests together became healthy and delivered separately labeled
speed, latitude, and longitude test values through Kuksa and Zenoh to the
actual local HTTP receiver. The two guests stayed healthy in sampled checks
for over three minutes. The test did not run CARLA or its host bridge.
Windows available memory was 10.27 GiB before the two-guest run and reached
a sampled minimum of 5.31 GiB; one Docker stats sample showed 2.11 GiB and
2.31 GiB for the two outer containers. These figures include the effects of
the current host and WSL state and are not an isolated comparison with 2 GiB.
Four guests and the full CARLA demo at 1.5 GiB remain unverified.

An initial isolated guest on Docker's default bridge reached healthy status
but its Windows Kuksa calls repeatedly timed out. After the test guest was
attached to the project's Compose network and restarted, its signal path
passed alongside the fresh guest. This does not independently establish the
cause of the earlier timeout. The first signal-check attempt also had a
test-harness error and the agent's cleanup forcibly stopped that isolated
guest; no original guest was removed.

The image entrypoint runs QEMU as a child of a Bash process. A standard
20-second Docker stop forced the isolated guest off with exit code 137 even
with at least 12 GiB available, while requesting poweroff inside the guest
later let both test guests exit with code 0. This suggests shutdown handling,
not only host load, warrants investigation; no permanent shutdown change
was made. The original guest 2 warning named a missing overlay snapshot path
(`-2`); interrupted imports or unclean stops are possible causes, not
established ones. The original guest 2 filesystem was not removed or repaired.

The human developer then chose to stop the four-guest test for now and
authorized a monitored restart of the original guest 2 for inspection.
The guest again logged the missing snapshot 83 path, and both its snapshot
directory and `fs` subdirectory were absent. No current guest mount referenced
that snapshot at inspection time; this does not establish which earlier mount
requested it or why it disappeared. The guest's `/data` filesystem was 90%
full, with about 285 MiB available. The Databroker, Zenoh router, and both
signal forwarders were listed as running; no guest OOM message appeared in
the inspected kernel log. The guest was shut down from inside the OS and
its container exited with code 0. No filesystem repair or deletion was made.

### 2026-12-02 - Staging the two-guest cloud test

The human developer decided to defer four-guest testing and next use two
regular 2 GiB Leda guests with CARLA and the existing bridge to test the
cloud endpoint. The 1.5 GiB four-guest configuration and the complete
four-vehicle CARLA pipeline remain future work. The human prioritized testing
the cloud now; whether the earlier memory findings were the reason for
choosing two guests was not separately stated. The agent supports a staged
test because the four-guest path and cloud delivery have not yet been
verified; agreement on the full reasoning is unknown.

The agent checked the current port and cloud configuration without starting
or changing the deployment. The four-instance Compose file publishes Kuksa
ports, not Zenoh on host port 8000. The CARLA script independently requests
Traffic Manager port 8000, which could conflict with another service on the
same machine. Cloud configuration uses the `HTTP_TARGET_URL` environment
variable and the Git-ignored `leda-four-instances/secrets/cloud_api_key` file.
Changing the outer Compose configuration may recreate a container and discard
its guest filesystem; an existing inner HTTP forwarder also refuses a
different configuration. The cloud endpoint, authentication, and two-guest
CARLA-to-cloud flow remain untested. No cloud credentials were read or
recorded and no cloud test was run.

### 2026-12-02 - Preparing the two-guest cloud configuration

The human developer confirmed that the earlier quickstart endpoint is still
correct and requested an end-to-end CARLA-to-cloud test with two Leda guests,
leaving the bridge to drop updates for vehicles 3 and 4. The agent added an
opt-in `cloud.env` with that endpoint and an empty Git-ignored key file under
`leda-four-instances/secrets/`. The local default remains unchanged. This
follows the runtime-secret and explicit-switch design in
[SystemDesign.md](SystemDesign.md).

Compose configuration validation confirmed all four services use the
confirmed endpoint with `cloud.env` and retain the local default without it;
the seven four-instance unit tests passed. The cloud test remains pending:
the API key must be supplied, CARLA was not listening, and the existing guest
filesystems need to be preserved while selecting the cloud configuration. No
guest was recreated and no request was sent to the cloud.

### 2026-12-02 - Interrupted two-guest cloud test

After the human developer supplied the key, started CARLA, and approved
temporarily renaming the existing guests, the agent started two fresh regular
cloud-configured guests and the unchanged host bridge. The original guest
filesystems were not replaced. Initial sampled free physical memory was
13.77 GiB; during simultaneous guest startup it fell below 2 GiB. Both guests
were still starting, so the agent stopped the attempt to limit host memory
pressure before spawning CARLA vehicles or sending telemetry.

Both guest OS shutdown requests succeeded and the outer containers exited 0;
Docker reported no OOM kills. Startup logs included JSON parsing errors while
the Databroker was starting; their cause is unconfirmed. The agent stopped the
bridge, preserved the stopped cloud test guests as `leda_four_cloud_1` and
`leda_four_cloud_2`, and restored the original guests' names. CARLA was left
running. The cloud endpoint, payload acceptance, and downstream delivery
remain untested. The next attempt needs more memory headroom and should boot
the guests in stages while monitoring resources.

### 2026-12-02 - Sequential cloud guest retry

The human developer stopped CARLA for a staged retry. Both preserved cloud
guests became healthy when started one at a time; their HTTP forwarders were
running with the correct vehicle IDs, and the unchanged bridge reported both
Kuksa connections ready. Free physical memory was about 5.5 GiB before
restarting CARLA. When CARLA was restarted, the memory guard detected less
than 2 GiB and requested guest shutdown before any cars or telemetry were
started.

Both cloud guests exited 0 without Docker OOM kills. The agent stopped the
bridge, kept the cloud guest filesystems, and restored the original guest
names; CARLA remained running. Cloud acceptance and the full CARLA-to-cloud
path are still unverified. The agent identified CARLA's documented Low
graphics quality as a possible next experiment, but its effect on host RAM
for this workload is unknown.

### 2026-12-02 - WSL restart and two-guest cloud test

The human developer suggested restarting WSL to reclaim memory and approved
stopping its running Ubuntu and Docker Desktop distributions. No Docker
containers were running at shutdown. Free physical memory rose from
12.98 GiB to 17.55 GiB immediately afterward; WSL and Docker restarted
automatically, and free memory was 16.40 GiB at the subsequent check.

With CARLA running, the agent started the two preserved cloud guests
sequentially and the unchanged bridge. Both guests became healthy. During a
roughly 45-second CARLA run, the bridge dropped vehicles 3 and 4 as intended.
Cloud forwarder logs recorded HTTP 200 for speed, latitude, and longitude
from each of vehicles 1 and 2, with no drop entries in the inspected logs.
About 10.2 GiB of physical memory was free in sampled checks during the run.
This establishes endpoint responses, not delivery to Pub/Sub or Splunk.

Near the end, CARLA displayed an internal streaming-session assertion and
the test client exited abnormally during cleanup. The cause and any
connection to the test's shutdown are unconfirmed. CARLA was no longer
listening when checked, so normal actor cleanup could not be independently
verified. The agent shut down both test guests cleanly, preserved their
filesystems, restored the original guest names, and stopped the bridge. The
current intended design and the cloud test README were updated with the
observed result and its limitations.

### 2026-12-02 - User-started CARLA cloud retry

The human developer requested another test with the Leda guests started first
and CARLA started by the human. The agent started the two cloud guests
sequentially and the unchanged bridge. Both guests and their forwarders were
ready before the human started CARLA. A roughly 45-second client run produced
HTTP 200 responses for speed, latitude, and longitude from both vehicles;
vehicles 3 and 4 were dropped as intended. No cloud-forwarder drop entries
were found in the inspected logs. Downstream Pub/Sub and Splunk were not
checked.

The test used one CARLA client and a timed loop exit rather than the prior
asynchronous interrupt. Nevertheless, the Python client again exited
abnormally during cleanup; Windows recorded exception `0xc0000409` in
`ucrtbase.dll`. The cause is unknown. A subsequent CARLA API check succeeded
and found no remaining vehicle actors. Sampled free memory was about 9 GiB
during the run. The agent shut down both test guests cleanly, preserved
their filesystems, restored the original guest names, and stopped the bridge;
the user-started CARLA server remained running.

### 2026-12-02 - Continuous cloud dashboard test

The human developer requested that the two-guest pipeline run continuously
while they test the Splunk dashboard. The agent started the existing cloud
guest 1, but guest 2 failed bootstrap because `/data` had no free space. The
agent shut it down cleanly, preserved it as `leda_four_cloud_2_full`, and
started a fresh cloud guest 2 without replacing the original guests. The
original guests remain stopped under their temporary preserved names.

Both active guests became healthy. The agent started the unchanged bridge
and CARLA sender as detached processes and left them running. Both guests'
forwarders repeatedly logged HTTP 200 for CARLA speed, latitude, and
longitude; vehicles 3 and 4 were dropped as intended. This confirms endpoint
responses, not receipt by Splunk. At a sampled check the host had 5.69 GiB
free, guest 1's `/data` was 100% full, and fresh guest 2's `/data` was 81%
full. The full filesystem is a reliability risk even though guest 1 was
still forwarding; no filesystem data was deleted or repaired. The cause of
the storage exhaustion and a safe long-term fix remain to be investigated.

### 2026-12-02 - Vehicle 2 mock sensors and storage follow-up

The human developer requested mock sensor updates for vehicle 2 alongside the
running CARLA pipeline. The agent started `mock_vehicle_sensors.py` against
Kuksa port `15557` as a detached process. The sender wrote all eight sensor
paths, and guest 2's HTTP forwarder logged HTTP 200 for each path. This
verifies cloud endpoint responses, not delivery to Splunk. At the check,
guest 2's `/data` was 81% full and the host had 9.67 GiB of free physical
memory.

**Future work:** The human developer requested an investigation of the storage
limits because signals are not meant to be saved anywhere. Determine what
occupies and grows the guest filesystems, including image imports and logs,
and find a safe way to prevent exhaustion without deleting needed data. A
guest previously ran out of space during an image import, but the complete
cause of the storage usage is not established. The current design says Kuksa
holds current values and components emit logs; clarify what temporary state
and logging, if any, are acceptable under the developer's stated intent
before changing retention or the design. See [SystemDesign.md](SystemDesign.md).

**Side note (read-only inspection of guest 1, 2026-12-02):** Guest 1's 2.8 GiB
`/data` was 100% full. By `du`, about 2.2 GiB was containerd overlayfs
snapshots (unpacked container filesystems), about 0.46 GiB was downloaded image
layers, and about 93 MiB was preloaded image archives under `/data/sdv-images`.
Nothing pointed to stored signals, but growth over time and container log sizes
were not measured, so a slow log leak is not ruled out. Next steps: snapshot
`du` periodically, compare guests 1 and 2, and list images and log sizes. The
pipeline was stopped afterward (graceful guest poweroff; guests preserved).

