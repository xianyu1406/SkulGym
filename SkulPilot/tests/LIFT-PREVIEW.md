# Testing a route through an observed impulse

This branch is a diagnostic comparison against d79dee0. A new process starts with no launch-specific state. Adjacent, same-form, valid displacement with a read-back direction or neutral command can teach a takeoff response. The rolling sample keeps actual joint speed and displacement, preferring the current form and reporting any cross-form use.

When the initial ground solve ends at a support that supplies an impulse, the planner projects the next launch from the simulated landing and two copies offset by one observed stride. Each projection calls the existing air solver with a private copy of the current planner state. Only alternative first contacts with higher predicted remaining cost can contribute a positive charge. A failed projection reports no evidence. For the current search only, a second choice can be made using the median extra cost. No link is erased. The quote is restored even if a solve fails. The projected body never becomes an actual actor or receives a live button.

## Conditions

The optional GYM_LIFT_PREVIEW variable is read only by the existing private, headless, isolated evidence writer. Absent means no preview. The observe arm computes a suggestion but applies the original quote. The apply arm uses the extra charge only when a usable route is available within the predicted budget. Both arms log lift-mode.txt and lift-bids.tsv in addition to the previous evidence files.

A changed first contact is not a measured saving. Compare the actual action tape, first physical contact, later return to start, target drift, time until the same destination, interruptions, effective progress and damage. Preserve non-exposure and failures. The clock in lift-bids.tsv covers the additional lookup and simulation. It excludes file writes.

## Unit tests

Use a new directory for outputs. With a local .NET Framework compiler, compile MotionFeedback.cs, MotionWorld.cs, ContactPlanner.cs, ImpulseFeedback.cs, ReachEvidence.cs, HandoffFeedback.cs, LiftPreview.cs and tests/LiftCheck.cs. The synthetic checks include missing or broken observation windows, a changed actor, a reversible price, mirrored terrain, alternative and sole exits. Existing contact-planner and replay tests on this branch also need LiftPreview.cs.

The optional preview_projection.py generates a separate offline driver from the quote reconstruction of the previous research branch. It has no engine. Its inferred inputs cannot prove that omitted in-engine controls and prices were the same.