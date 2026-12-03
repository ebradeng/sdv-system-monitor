# Kuksa signals in the Leda quickstart image

## Inspection scope

On 2026-12-02, a clean, network-isolated instance of the locally available
`ghcr.io/eclipse-leda/leda-distro/leda-quickstart-x86:latest` image
(`sha256:b6681073f1e3d02f26e696b2bbd43564b3166ced79ce48daf8d0e608bea488e8`)
reported Leda `test-0.1.0-M3-rc`, build `20231120105051`. Its
`/data/var/containers/manifests/databroker.json` configures the Kanto image
`ghcr.io/eclipse/kuksa.val/databroker:0.4.1` with no VSS override.

The clean guest had no preloaded Databroker image and could not pull it while
network-isolated. For inspection, the configured image was pulled separately,
imported into that guest, and started with its default environment, using host
networking inside the isolated guest. It reported Databroker 0.4.1, commit
`6690ca970a2f7dd8245bd00f6b10788eaad755b5`, and loaded
`vss_release_4.0.json`. The pulled image digest was
`sha256:4cbfcf33c9026565cd8917e1a21b53618df39dcd70907a3e4c9e54813e8d02b3`.
The catalog's SHA-256 was
`925d9e1b5bd187694b3e03051a50777fdd5b46a5a5c4f48fd49ca270a07cdc50`,
matching the guest's `/usr/share/vss/vss_rel_4.0.json`. The guest also
contains VSS 2.2 and 3.1.1 files, but their presence does not mean they are
loaded by this broker.

These are observations of a clean image and its configured broker, not proof
that a previously modified Leda guest has the same broker, configuration, or
registered signals. The Compose image tag is unpinned and may change.

## Registered signals

A live `get_metadata(["Vehicle.**"])` query returned **910** entries:
379 sensors, 425 actuators, and 106 attributes. The 379 sensors use these
data types:

| Datatype | Count |
|---|---:|
| `float` | 181 |
| `boolean` | 104 |
| `string` | 31 |
| `uint8` | 25 |
| `uint16` | 13 |
| `int16` | 8 |
| `double` | 6 |
| `uint32` | 5 |
| `int32` | 3 |
| `int8` | 2 |
| `string[]` | 1 |

This list describes types registered in this catalog, not every type the
Databroker might support. The array sensor is `Vehicle.OBD.DTCList`. Metadata
also returned one `uint8[]` entry among the non-sensor entries.

The requested categories have these sensor paths in the inspected model.
Datatypes come from the live query; units come from the loaded catalog because
the inspected client returned `None` for the metadata unit field.

| Category | Signal path | Datatype | Unit |
|---|---|---|---|
| Speed | `Vehicle.Speed` | `float` | km/h |
| Position | `Vehicle.CurrentLocation.Latitude` | `double` | degrees, WGS 84 |
| Position | `Vehicle.CurrentLocation.Longitude` | `double` | degrees, WGS 84 |
| Tire pressure | `Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure` | `uint16` | kPa |
| Tire pressure | `Vehicle.Chassis.Axle.Row1.Wheel.Right.Tire.Pressure` | `uint16` | kPa |
| Tire pressure | `Vehicle.Chassis.Axle.Row2.Wheel.Left.Tire.Pressure` | `uint16` | kPa |
| Tire pressure | `Vehicle.Chassis.Axle.Row2.Wheel.Right.Tire.Pressure` | `uint16` | kPa |
| Battery | `Vehicle.Powertrain.TractionBattery.StateOfCharge.Current` | `float` | percent |
| Cabin temperature | `Vehicle.Cabin.HVAC.AmbientAirTemperature` | `float` | celsius |

The position signals above are geographic coordinates, not CARLA's local
X/Y coordinates. A mapping or a suitably registered model for local
coordinates still needs to be established. HVAC station `Temperature` entries
in this catalog are actuators, not cabin-temperature sensor entries.

## Discovery and repeated updates

In the inspected broker, `Vehicle.*` returned 22 metadata entries directly
under `Vehicle`, while `Vehicle.**` returned 910 entries throughout the tree.
This is a **Kuksa dotted path query**, not Zenoh's `Vehicle/**` key
expression. Metadata discovery alone does not establish wildcard subscription
behavior or make the current provider generic.

A separate current-value subscription to `Vehicle.Speed` observed `29.0`
and `30.0` after three writes: `29.0`, `29.0`, `30.0`. The repeated `29.0`
was not delivered to that subscriber. This is one controlled test of the
default 0.4.1 broker and its V1 current-value client, not proof about all APIs
or signal configurations. It means this subscription alone cannot satisfy
the desired requirement to forward every real sensor update for liveness.
Do not treat a periodic re-send of a cached value as proof of sensor health.

The current upstream [Databroker user guide](https://github.com/eclipse-kuksa/kuksa-databroker/blob/main/doc/user_guide.md#signal-change-types)
states that all signals were registered as `OnChange` through version 0.4.1,
and that from 0.4.2 sensors and actuators default to `Continuous`. A broker
upgrade is therefore a possible approach, but it has not been tested with
this Leda image, provider, or pipeline; compatibility and actual repeated
delivery must be verified before adopting it.

**Update (2026-12-02).** Databroker 0.6.1 was tested in this Leda image. Run
with `--insecure --address 0.0.0.0 --enable-databroker-v1`, it delivered every
repeated write with a new timestamp, and Leda's HVAC and seat services
connected without errors. Databroker 0.7.x removes `sdv.databroker.v1`, and
Leda's seat, HVAC and CAN feeder services failed against 0.7.2 with gRPC
`UNIMPLEMENTED`. Through the Kuksa Python client 0.6.0, `get_metadata(["Vehicle.**"])`
on 0.6.1 returned 1321 entries (the 0.4.1 query above returned 910), so the
signal inventory above is specific to 0.4.1.

## Inspect a running single-signal guest

The following read-only query prints all registered paths and their types from
the existing Databroker. Run it in PowerShell after the single-signal Leda
container and its Databroker are running. It uses the Python Kuksa client
already installed in the guest; it does not change signal values.

```powershell
@'
from kuksa_client.grpc import VSSClient

with VSSClient("127.0.0.1", 30555) as client:
    entries = client.get_metadata(["Vehicle.**"], timeout=30)
    print("Registered entries:", len(entries))
    for path, metadata in sorted(entries.items()):
        print(path, metadata.entry_type.name, metadata.data_type.name)
'@ | docker exec -i leda_single_signal_1 ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -p 2222 root@127.0.0.1 python3 -
```

The Databroker image and VSS catalog are supplied by Eclipse Kuksa. For the
broader VSS data model, see the
[COVESA VSS datatype documentation](https://covesa.github.io/vehicle_signal_specification/rule_set/data_entry/data_types/);
it may describe a newer VSS version than the 4.0 catalog inspected here.
