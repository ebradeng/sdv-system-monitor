# Example: a saved doc worth trusting

The first doc saved in `ToolDocumentation/` is
`ToolDocumentation/kuksa/leda-quickstart-0.4.1.md`. It is a good model to
copy.

## What it records

- **The version in the file name** (`-0.4.1`), so `scripts/search_docs.py`
  can show it even without a header line.
- **How the facts were obtained**, under "Inspection scope": a clean,
  network-isolated instance of the Leda quickstart image, inspected on
  2026-12-02.
- **Exact identities**, not just names: the image digest, the Leda release it
  reports (`test-0.1.0-M3-rc`), the Databroker version and commit, and the VSS
  catalog it loaded (`vss_release_4.0.json`) with its SHA-256.
- **The part we use:** a table of the signals this project needs (tire
  pressures, speed, position, battery, cabin temperature) with their exact
  VSS paths, data types and units, for example
  `Vehicle.Chassis.Axle.Row1.Wheel.Left.Tire.Pressure`, `uint16`, kPa.
- **How to repeat the check:** a section on inspecting a running guest, and
  notes on how discovery and repeated updates behaved.

## Why that matters

When someone later asks "is this still true?", they can compare the digest or
version with what they run, instead of guessing. It also shows why the version
matters: the V2 setups swap this 0.4.1 broker for 0.6.1, whose catalog
`SystemDesign.md:52` says is not documented yet. That is exactly the next
doc worth saving.

To start a new doc, copy `resources/doc-template.md`.
