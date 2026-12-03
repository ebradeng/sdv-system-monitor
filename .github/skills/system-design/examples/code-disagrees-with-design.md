# Example: the code disagrees with the design

These are real disagreements between `SystemDesign.md` and the
`leda-multi-vehicle/` folder (vehicles 3 and 4) as of December 2026.

## What the two sides say

| Topic | Design | Code in `leda-multi-vehicle/` |
|---|---|---|
| Signal names | `signal` is the full VSS path, e.g. `Vehicle.Speed` (`SystemDesign.md:189`) | Short names such as `front_left_tire_kpa` (`zenoh_connector.py:32-37`) |
| Kuksa Databroker | 0.6.1, decided, because 0.4.1 discards a repeated identical write (`SystemDesign.md:131-137`) | Leda's stock 0.4.1; the bootstrap does not swap it (`scripts/bootstrap-leda.sh`) |
| Kuksa host port for vehicle 3 | `15558` (`SystemDesign.md:35`) | `55555` (`compose.yaml:32`) |

The first difference is visible on the Splunk dashboard: vehicles 1 and 2 send
`Vehicle.Speed`, while vehicles 3 and 4 send `front_left_tire_kpa`. The
second was seen in testing: when the mock sent the same tire value twice, the
second reading never reached the receiver.

## What not to do

- Don't edit `SystemDesign.md` to match `leda-multi-vehicle/`. The design
  records reasons (for 0.6.1, that a working but idle sensor must still be
  visible), and the code may simply predate them.
- Don't "fix" `leda-multi-vehicle/` to match without asking. Its short signal
  names come from Ethan's sensor mock, which the dashboard was built around,
  so changing them can break dashboard panels.

## What to do

Report both sides and leave the decision to the team:

> **The design and `leda-multi-vehicle/` disagree in three places.**
>
> 1. **Signal names:** the design requires the full VSS path
>    (`SystemDesign.md:189`); `leda-multi-vehicle/zenoh_connector.py:32-37`
>    sends short names like `front_left_tire_kpa`. The dashboard currently
>    receives both styles.
> 2. **Databroker:** the design decided 0.6.1 (`SystemDesign.md:131`);
>    `leda-multi-vehicle` runs Leda's stock 0.4.1, so repeated identical
>    readings are dropped.
> 3. **Ports:** vehicle 3 is `15558` in the design (`SystemDesign.md:35`) and
>    `55555` in `leda-multi-vehicle/compose.yaml:32`.
>
> For each one: should `leda-multi-vehicle` change to match the design, or
> should the design change? Signal names also affect the Splunk dashboard.

When the team answers, follow `updating-after-a-decision.md`.
