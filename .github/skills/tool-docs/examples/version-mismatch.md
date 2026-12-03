# Example: catching a version mismatch

> **Question:** I tested my connector against the local Kuksa databroker and
> it worked. Will it behave the same inside every Leda vehicle?

## What the versions show

`python scripts/pinned_versions.py` and the saved inspection
`ToolDocumentation/kuksa/leda-quickstart-0.4.1.md` show **three** Kuksa
Databroker versions in this one project:

| Where | Databroker | Source |
|---|---|---|
| Local development (`leda/`) | 0.7.1 | `leda/docker-compose.yml:5` |
| Leda image as shipped, used by `leda-quickstart/` and `leda-multi-vehicle/` | 0.4.1 | `ToolDocumentation/kuksa/leda-quickstart-0.4.1.md` |
| `V2-leda-carla-bridge/` setups, whose bootstrap swaps the broker | 0.6.1 | `scripts/bootstrap-leda.sh:89` in each setup |

The Python client is `kuksa-client==0.6.0` everywhere. The client and broker
versions are separate things.

## Bad answer

> Yes, it's the same Kuksa databroker.

## Good answer

> Not necessarily. Three broker versions are in use (table above), and they
> behave differently. `SystemDesign.md:131-137` records one difference that
> matters to us: through 0.4.1 every signal is `OnChange`, so a repeated
> identical write is discarded, while from 0.4.2 sensors are `Continuous`.
> A connector tested on 0.7.1 will therefore see repeated readings that
> `leda-multi-vehicle` (0.4.1) never delivers. SystemDesign.md also notes that
> 0.7.x removed the `sdv.databroker.v1` API that Leda's own services use.
>
> Test against the version the vehicle actually runs, and check a running
> vehicle with `kanto-cm list`.

It gives each version with where it came from, uses the project's own
recorded behaviour rather than a guess, and says how to check.
