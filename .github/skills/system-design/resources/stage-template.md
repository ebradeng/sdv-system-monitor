# Template: describing a pipeline stage

Use one section per stage in `SystemDesign.md`, in pipeline order (vehicle data
sources, Kuksa, Zenoh, Cloud Run, Pub/Sub, Splunk). Leave out any heading that
has nothing to say yet. Don't fill it with guesses.

```markdown
## <Stage name>

**Purpose:** what this stage is for, in one or two sentences.

**Receives:** from which stage, over what (Kuksa gRPC, Zenoh key, HTTP POST, Pub/Sub topic).

**Produces:** to which stage, over what.

**Contract:** the exact shape of what it produces. Write these down even when
they feel obvious, because they break silently when two people change things:
- key or topic name, e.g. `sdv/<vehicle-id>/tire_pressure`
- payload fields and their types, e.g. `vehicleId` (string), `timestamp` (UTC ISO 8601)
- units, e.g. kPa

**Behaviour that matters:** anything other stages rely on, e.g. "publishes only
the tires that changed", "retries every 3 s if Kuksa is down".

**Decisions and why:** decided -> the reason it was decided that way.

**Open:** questions the team hasn't decided yet, marked as open.
```
