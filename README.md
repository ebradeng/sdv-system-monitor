# SDV system monitor

This project explores monitoring simulated vehicles: CARLA and mock sensors
produce readings, Eclipse Leda hosts each vehicle's Kuksa Databroker, and
Zenoh forwards individual signal updates to an HTTP receiver.

## Current bridge

The [four-instance Leda and CARLA setup](V2-leda-carla-bridge/leda-four-instances/README.md)
routes four vehicle IDs to separate Leda instances. It can send updates to a
local receiver or a Cloud Run endpoint. See the [architecture diagram](V2-leda-carla-bridge/architecture.svg)
for the data flow and [system design](SystemDesign.md) for the intended
contracts and open questions.

Install Docker Desktop separately to run this setup. CARLA 0.9.16 must also
be downloaded and installed separately for CARLA tests. Neither tool is
included in this repository.

On the development host, four Leda instances ran without CARLA, while two
instances ran alongside CARLA. A short two-instance CARLA test received HTTP
200 responses from Cloud Run; downstream Pub/Sub and Splunk delivery was not
verified, and CARLA cleanup failures remain unresolved.

The four-instance setup uses image archives from the sibling
[single-signal setup](V2-leda-carla-bridge/leda-single-signal/README.md).
The archives are ignored by Git and must be prepared on a fresh checkout.

## Other material

- [Two-vehicle Leda setup](leda-multi-vehicle/README.md): an earlier sensor
  and generic-signal pipeline with one-command runs.
- [Leda Docker quickstart](leda-quickstart/README.md): the earlier
  single-vehicle tire-pressure pipeline.
- [Original Leda setup](leda/README.md): the first tire-pressure prototype.
- [Tool documentation](ToolDocumentation/README.md) and
  [development diary](ProgressDiary.md).
