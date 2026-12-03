# Example: answering a design question

Two questions about this repo: one the design answers, one it doesn't.

## 1. The design answers it

> **Question:** What exactly should the HTTP bridge send for one reading?

**Good answer:**

> `SystemDesign.md:178-193` (Kuksa to Zenoh to HTTP): one JSON object per
> update, with exactly the fields `vehicleId`, `signal`, `value` and
> `timestamp`. `vehicleId` is a string, `signal` is the **full VSS path** (for
> example `Vehicle.Speed`), `value` keeps its JSON type (numbers stay numbers),
> and `timestamp` is a UTC ISO 8601 string. NaN or infinity is logged and
> dropped, not sent.

It quotes the file and cites the lines, so the reader can check it.

## 2. The design does not answer it

> **Question:** Which Splunk index and field names should the dashboard search?

**Bad answer:**

> Use `index=sdv` and `stats latest(value) by vehicleId, signal`.

That comes from what the forwarder happens to do today
(`bridges/pubsub_to_splunk.py` sends to index `sdv`), not from a design
decision. Presenting it as the design turns one implementation detail into
everyone's assumption.

**Good answer:**

> The design doesn't decide this. `SystemDesign.md:223-228` (Cloud to Splunk)
> only lists the path, Cloud Run → Pub/Sub → forwarder → Splunk HEC →
> dashboard, and says "the cloud-side changes needed for the
> individual-signal contract remain to be coordinated."
>
> For reference, the current forwarder sends events to index `sdv`
> (`bridges/pubsub_to_splunk.py`). If the team agrees on the index and how the
> dashboard reads the fields, it should be written into the Cloud to Splunk
> section.

It says plainly that the design is silent, keeps what the code does separate
from what the design says, and points to where the decision should be recorded.

`scripts/design_outline.py` lists every line, like `SystemDesign.md:228`, that
marks something as open, which makes this kind of answer quick to check.
