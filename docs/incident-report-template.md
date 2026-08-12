# Incident report template

Written when a live capability does something the spec did not describe.
Copy the block below and fill in every line.

The point is not to record blame or to rank the event on a severity scale. It
is to state what the system did against what it was specified to do, name the
class of bug so the same question can be asked of every other capability, and
leave the decision about what to change to a human who can see the options.

---

```markdown
## Incident: <short name> (<date>)

**Capability:** <registered name, and the state it was in at the time>

**Specified behaviour:** what this capability was defined to do, quoted from
the spec or the registered phrase set. If the spec was silent on this case,
say that plainly, because a silent spec is itself the finding.

**What happened:** the actual behaviour, with the audit-log lines and the
message references that show it. Facts only, no interpretation yet.

**Deviation:** the difference between the two above, stated in one sentence.

**Mechanism:** how the deviation became possible. Which guard did not run,
which comparison was not exact, which path was not covered. Trace it to a
specific line, not to a general quality.

**Class:** the general class of bug, in plain words, plus one sentence on where
else in this system the same class could plausibly bite. Examples: fail-silent
path, missing exactness check, race between two intake paths, stale state read,
guard registered for one capability but not the sibling it was copied from.
This line is what makes the fix transferable instead of local.

**Blast radius:** who saw the output, how many times, and over what period.
Say how you established the count.

**Immediate action taken:** normally a demotion, with the timestamp. State
whether anything reached a customer before the demotion landed.

**Options:** two or three real options with their trade-offs, not a single
recommendation dressed as an analysis. Include the option of leaving the
capability in draft indefinitely, which is sometimes the right answer.

**Decision:** what was chosen, by whom, and on what date.

**Re-promotion terms:** what specifically has to be true before this capability
goes live again. Name the evidence, not a length of time. Re-promotion is its
own gate: the clean-run count is back at zero and the earlier evidence does not
carry over.
```

---

## Why there is no severity field

A severity label sets an expectation about response before anyone has read the
mechanism, and in practice it gets negotiated rather than measured. The
blast-radius line carries the same information as a fact, and the class line
carries the part that is still useful in six months.
