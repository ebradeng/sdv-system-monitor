# Example: updating the design after a decision

`SystemDesign.md` already contains a decision written the right way: the
Kuksa Databroker version (`SystemDesign.md:131-144`). This example compares
it with a weak version of the same update.

## Weak update

> We use Kuksa Databroker 0.6.1.

This records *what* was chosen but not *why*. Six weeks later nobody can tell
whether the reason still holds, or whether upgrading to 0.7 is safe.

## The update as it is in SystemDesign.md (good)

It says, in its own section:

- **The decision, marked as decided:** "Databroker version: 0.6.1 (decided)."
- **The reason:** through 0.4.1 every signal is `OnChange`, so a repeated
  identical write is discarded, and the requirement that every real update is
  forwarded (so a dashboard can tell an idle but working sensor from a failed
  pipeline) cannot be met.
- **The alternative rejected, and why:** 0.7.x removed the
  `sdv.databroker.v1` API that Leda's own HVAC and seat services and CAN
  feeder use; they failed against 0.7.2 with gRPC `UNIMPLEMENTED`.
- **How it is applied:** the bootstrap swaps the broker container's image in
  `/data/var/containers/manifests/databroker.json`.
- **What was and wasn't verified:** writing `7, 7, 8, 8, 8` produced exactly
  five messages; the HVAC and seat services were only checked through their
  logs.

What makes it good:

- **It keeps the reason and the rejected option.** The choice is visible in
  the code anyway; the constraint behind it is not.
- **It sits in the stage it affects** (Kuksa to Zenoh to HTTP), not in a
  changelog at the end.
- **It separates verified from unverified**, so nobody over-trusts it.

## Next decision to record this way

When the team settles the signal naming question from
`code-disagrees-with-design.md` (full VSS paths or short names), write it the
same way: the decision, why, the option rejected, and what the dashboard must
do. Go through `resources/decision-checklist.md` before saving.
