# Agent Guardrails

A working template for letting an LLM agent act toward real customers under
**earned, per-capability autonomy**: the agent starts by drafting everything for
a human, and each individual thing it can do goes live only after that specific
thing has been checked in production and recorded as correct.

The pattern was extracted from a production agent that handles live customer
messages for a small service business. This repo is a clean, generic
reimplementation of its guardrails. It carries none of that system's prompts,
message wording, customer data, business identity, or history.

Run it:

```
python demo.py --auto                        # four messages, four outcomes
python -m unittest discover -s tests -v      # the guardrail tests
```

---

## The problem with an on/off switch

Most agent deployments have one autonomy setting. Either a human reads every
message before it goes out, or the agent is live and sends on its own.

Both settings are wrong in customer-facing work.

Reviewing everything means the agent saves nobody any time, so it gets
switched off or, worse, waved through. Turning the agent fully live arms every
send path it has at the same moment, including the paths nobody has watched
yet. Confidence built by watching the agent acknowledge fifty routine messages
correctly is then spent on a refund conversation the agent has never handled.
The evidence supports one behaviour and gets applied to all of them.

The failure is in the granularity of the switch, not in the agent.

## The model

**Autonomy is a property of a capability, not of the agent.**

Every distinct thing the agent can do is registered by name, and every one of
them carries its own state, its own evidence record, and its own promotion
decision. Turning one live says nothing about any other. There is deliberately
no function anywhere in this repo that promotes more than one capability at a
time.

Seven parts, all of them in the code:

### 1. A capability registry

Every action the agent can take is a named entry with a state, a content class,
and a list of the evidence behind its current state. An action the agent
invents at runtime is not in the registry, and anything not in the registry is
refused. See `guardrails/registry.py` and `config/capabilities.json`.

### 2. Two states, per capability

`draft` means the agent proposes and a human decides. `live` means this one
capability sends without waiting. Nothing else is a state, and the promotion
from one to the other happens for one capability at a time.

### 3. Two content classes

**Fixed wording** capabilities may only send text that a human wrote and
registered in advance. The model's job is to pick which registered phrase fits.
At the send boundary the outgoing text is compared to the registered set by
exact string match, so a phrase the model tightened up, punctuated differently,
or extended with a friendly closing does not match and does not go out. This is
what makes "the model cannot change our wording" a fact about the system rather
than an instruction the model is asked to follow.

**AI composed** capabilities produce text written fresh each time. These are
never promotable, whatever their evidence record shows, because sampling
yesterday's output tells you nothing about the sentence the model is about to
write. A human reads every one of them before a customer does.

That split is what makes autonomy safe to grant at all. The capabilities that
can go live are the ones where the only thing being delegated is judgment about
*which* pre-approved reply fits, and the words themselves were approved by a
person days earlier.

### 4. A human approval channel

A drafted message goes to a human with the reason it was held, the customer's
message, and the proposed reply. The human approves, edits, or declines, and
the answer is bound to that specific draft. In this repo that channel is a
console prompt; in the system this came from it was a chat app. The transport
does not matter. What matters is that the loop closes against an identified
draft, so an approval can be attributed afterwards.

Silence is never consent. A draft with no answer stays unsent, and the code
that implements the approval channel returns a rejection when it runs out of
reviewer answers.

### 5. Promotion requires recorded evidence

Promotion is a gate with terms, not a judgment call in the moment:

- a fixed number of drafts of that capability, reviewed by a human and recorded
  as correct, before it is eligible;
- a limit on how many capabilities may sit live-but-not-yet-validated at once,
  so the number of things being watched stays small enough that they are
  genuinely being watched;
- content class `ai_composed` blocks promotion outright.

Demotion has no terms at all. It is one call with a reason string, and it takes
effect immediately. Promotion resets to zero, so a capability coming back after
an incident earns its autonomy again from the beginning rather than inheriting
credit from before the incident. Making the way back cheaper than the way
forward is the point.

### 6. Validation windows

A capability that just went live is live but not yet validated. It stays in
that window until a real send has been reviewed against the real customer
thread. Two rules apply during the window: the count of open windows is capped,
which throttles how fast the whole system can be promoted, and the window is
closed by a human recording what they checked, not by time passing.

### 7. Incident handling

When a live capability does something the spec did not describe, the response
is a demotion and a written record: what happened against what was specified,
the mechanism, the class of bug, and what the options are. The template is in
`docs/incident-report-template.md`.

The class line does the long-term work. Naming a failure as, say, a
fail-silent path or a missing exactness check turns one closed ticket into a
question you can ask of every other capability: where else could this same
class bite? That is how a set of one-off fixes becomes a system that gets
harder to break.

## The audit trail

Every decision writes one line before anything leaves: what was proposed, which
capability, what state that capability was in at the time, whether it was sent,
drafted, approved, declined, or skipped, why, and who the actor was. Sends by
the agent are attributed to the agent. Sends after approval are attributed to
the human who approved them.

The tests assert that the outbox and the audit trail cannot diverge. An action
nobody can attribute afterwards is the same problem as an action nobody
authorised.

## The tests are the deliverable

`tests/test_guardrails.py` is the part to read first if you read code. Each
test encodes a class of failure that a customer-facing agent can actually
produce:

| The guarantee | What it prevents |
| --- | --- |
| An unpromoted capability can never send | Confidence earned on one behaviour spending itself on another |
| An unknown capability fails closed | An action the model invented reaching a customer |
| Promoting one capability arms only that one | A single switch quietly going live everywhere |
| Fixed wording cannot be altered, at all | Approved copy drifting one small edit at a time |
| Composed prose never sends unattended | Unreviewed text reaching a customer |
| A dry-run marker can never reach a customer | Test scaffolding leaking into production output |
| Delivery failure falls back to a human | A reply being lost silently when the platform errors |
| No reviewer answer is not consent | An unattended queue resolving itself as approval |
| One inbound message gets one reply | Duplicate replies when two intake paths see the same message |
| Promotion refuses without recorded evidence | Autonomy granted on a good feeling |
| The validation window is capped | More unvalidated behaviour in flight than anyone can watch |
| Demotion is one call and resets the ladder | A slow or negotiated retreat during an incident |

## Reading the code

| File | What it holds |
| --- | --- |
| `guardrails/dispatch.py` | The single place a message can leave. Start here. |
| `guardrails/registry.py` | Capabilities, states, and the promotion ladder. |
| `guardrails/guards.py` | The send-boundary checks, each one small and fail-closed. |
| `guardrails/approval.py` | The human channel: console, plus a scripted one for tests. |
| `guardrails/audit.py` | The record. One line per decision. |
| `guardrails/adapter.py` | A mock messaging platform, an outbox, and the dedupe store. |
| `config/capabilities.json` | The promotion ladder as config. |
| `docs/promotion-ladder.md` | How a capability moves between states, and who decides. |
| `docs/incident-report-template.md` | What gets written when a live capability deviates. |

Python 3.9 or newer. No dependencies, no credentials, no network calls.

## Adapting it

Replace `MockMessagingAdapter` with your platform, replace `ConsoleApproval`
with wherever your reviewers already are, and put the registry's state
somewhere that survives a restart. Keep three things intact, because they are
what the guarantees rest on: one chokepoint that every outbound message passes
through, guards that fail closed, and an audit line written before the send
rather than after it.
