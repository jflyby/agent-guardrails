# The promotion ladder

How one capability moves between states. Every capability climbs this
separately, and where one of them sits says nothing about any other.

## The rungs

**1. Registered, draft.** The capability exists in `config/capabilities.json`
with `state: "draft"`. The agent may propose it. Every proposal goes to a human.

**2. Accumulating evidence.** Each time a human reviews a draft of this
capability and finds it correct, that is recorded on the capability with a note
saying what was checked. The note matters more than the count: "reviewed
2026-03-06, correct phrase for an arrival time" is evidence, "looked fine" is
not.

**3. Eligible.** The recorded clean runs reach `required_clean_runs`. Eligible
is not promoted. It means the gate will now open if the other terms are met.

**4. Promoted, inside its validation window.** The capability is live and
sending on its own, and is not yet validated. Promotion is refused while
`max_unvalidated` capabilities are already in this state, which is what stops
the whole system from being promoted in a single afternoon.

**5. Validated.** A human has reviewed at least one real live send against the
real customer thread and recorded what they checked. The window closes. Nothing
about this is time-based: an untouched capability stays in its window
indefinitely, and that is the correct outcome, because no live evidence exists
for it yet.

## What blocks a promotion

- fewer recorded clean runs than the ladder requires;
- the validation window cap is already full;
- the capability's content class is `ai_composed`, which is a permanent block
  and not a threshold that can be met.

## Going back down

Demotion takes one call with a reason:

```python
registry.demote("arrival_window_ack", "spec deviation on a live send, see incident report 2026-03-14")
```

It takes effect immediately, and it resets the recorded clean runs to zero. A
capability returning from an incident climbs the ladder again from the bottom.
Re-promotion is its own gate and does not inherit the evidence that preceded
the demotion, because that evidence is exactly what the incident called into
question.

The asymmetry is deliberate. Promotion is slow and needs evidence. Demotion is
one line and needs only a reason. Nobody should have to argue for pulling a
capability while a live problem is running.

## Who decides

The ladder mechanises the terms, not the judgment. A human decides whether a
draft was correct, whether a live send was right, and whether to promote at
all. The code's job is to make sure the terms cannot be skipped by someone in a
hurry, including someone in a hurry who wrote the terms.
