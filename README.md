# Agent Guardrails

A template for letting an LLM agent talk to real customers without handing it everything at once. The agent starts by drafting every reply for a human. Each thing it can do goes live separately, after that specific thing has been reviewed in production and recorded as correct.

> **Evaluating this as portfolio work?** Read [From Useful Drafts to Earned Autonomy](docs/case-study.md) for the operating problem, production failure, design decisions, and regulated-work translation behind the implementation.

## What this demonstrates

This repository shows how I approach AI work: start with the real decision, define who owns it, observe the system in production, convert failures into enforceable boundaries, and expand autonomy only where the evidence supports it.

Run it:

```
python demo.py --auto                        # four messages, four outcomes
python -m unittest discover -s tests -v      # the guardrail tests
```

## Background

This comes from a production agent that answers customer messages for a small hospitality business. A customer writes in, the agent proposes a reply, and depending on the capability it either sends or waits for approval.

That system started with everything in draft mode, and capabilities went live one at a time as review evidence built up. The rules in this repo are the ones that survived real use. The exact-match rule on fixed wording exists because a live capability once sent a message early, with wording the model had "improved". The rule that demotion wipes a capability's review history exists because after that incident, the old history was the part we could no longer trust.

This repo is a clean reimplementation of those guardrails. It contains no prompts, message wording, customer data, or business identity from the original system.

## Why not one on/off switch

Most agent deployments have a single autonomy setting: either a human reviews every message, or the agent sends on its own.

Neither holds up in customer-facing use. Full review means the agent saves nobody any time, so the reviewing gets sloppy or the agent gets switched off. Going fully live arms every send path at once, including the ones nobody has watched yet. You watch the agent handle fifty routine acknowledgments correctly and that confidence quietly extends to a refund conversation it has never had.

So the switch here is smaller: autonomy belongs to a capability, not to the whole agent.

## How each reply is handled

Drafts stay inside the controlled workflow until they are either pre-approved for agent sending or reviewed by a human. The workflow separates the external input, the controlled internal decisions, and the external outcome.

![Agent Guardrails message decision path](docs/message-decision-path.svg)

| Check | Requirement for agent send |
| --- | --- |
| Capability | Registered |
| State | Live |
| Content | Fixed wording |
| Text | Exact registered match |

Every external action has a recorded authorization before it occurs, and its delivery outcome is recorded afterward.

Every distinct thing the agent can do is registered by name in `config/capabilities.json`. Each capability has its own state, its own review record, and its own promotion decision. Nothing in this repo promotes more than one capability at a time, on purpose.

### States

A capability is either `draft` (the agent proposes, a human decides) or `live` (this one capability sends without waiting). There is no third state.

### Content classes

Fixed-wording capabilities can only send text a human wrote and registered in advance. The model picks which registered phrase fits, and at the send boundary the outgoing text is compared to the registered set by exact string match. A phrase the model tightened up, punctuated differently, or extended with a friendly closing does not match, so it does not go out. "The model cannot change our wording" is enforced by the comparison, rather than being an instruction we hope the model follows.

AI-composed capabilities produce fresh text every time. They can never be promoted, no matter how good their review record looks, because checking yesterday's output tells you nothing about the sentence the model is about to write. A human reads every one before a customer does.

This split is what makes autonomy safe to grant. The capabilities that can go live are the ones where the model is only choosing which pre-approved reply fits.

### Approval

A held draft goes to a human with the reason it was held, the customer's message, and the proposed reply. The human approves, edits, or declines, and the answer is tied to that specific draft. Here the channel is a console prompt; in the original system it was a chat app. The transport doesn't matter much. What matters is that the approval is bound to an identified draft so it can be attributed later.

A draft with no answer stays unsent. When the approval channel runs out of reviewer answers, it returns a rejection.

### Promotion

Promotion has fixed terms: a set number of drafts reviewed and recorded as correct, room under the cap on how many capabilities can be live but not yet validated, and a content class that allows it at all. The cap keeps the number of things being watched small enough to actually watch.

Demotion has no terms. It is one call with a reason string, it takes effect immediately, and it resets the review count to zero. A capability coming back after an incident starts over instead of inheriting credit from before the incident. Going back down is deliberately much cheaper than going up, so nobody has to argue for pulling a capability while a live problem is running.

### Validation windows

A capability that just went live stays "unvalidated" until a human reviews a real send against the real customer thread and records what they checked. The window is closed by that review, never by time passing.

### Incidents

When a live capability does something the spec didn't describe, it gets demoted and written up: what was specified, what happened, the mechanism, and the class of bug. The template is in `docs/incident-report-template.md`.

The class line is the useful part long term. Naming a failure as a fail-silent path, or a missing exactness check, gives you a question to ask of every other capability: where else could this bite?

## Audit trail

Every delivery attempt has two stages in the audit trail. First, the system records who authorized the action before anything leaves. Then it records whether delivery succeeded or failed. Sends by the agent are authorized by the agent's live capability; sends after review are authorized by the human who approved them.

The tests inspect the audit log at the instant delivery begins. They assert that authorization already exists, that a failed audit write prevents the send, and that confirmed sends cannot diverge from the outbox.

## Tests

`tests/test_guardrails.py` is the part to read first if you read code. Each test pins down a failure that customer-facing agents actually produce:

| The guarantee | What it prevents |
| --- | --- |
| An unpromoted capability can never send | Confidence earned on one behaviour being spent on another |
| An unknown capability fails closed | An action the model invented reaching a customer |
| Promoting one capability arms only that one | A single switch quietly going live everywhere |
| Fixed wording cannot be altered | Approved copy drifting one small edit at a time |
| Composed prose never sends unattended | Unreviewed text reaching a customer |
| Authorization exists before delivery starts | An external action with no durable decision record |
| A dry-run marker can never reach a customer | Test scaffolding leaking into production output |
| Delivery failure falls back to a human | A reply getting lost when the platform errors |
| No reviewer answer is not consent | An unattended queue approving itself |
| One inbound message gets one reply | Duplicate replies when two intake paths see the same message |
| Promotion refuses without recorded evidence | Going live with no review history |
| The validation window is capped | More unvalidated behaviour in flight than anyone can watch |
| Demotion is one call and resets the ladder | A slow retreat during an incident |

## Project layout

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

This is a pattern with a small reference implementation, meant to be read and adapted rather than installed. It isn't a framework and it doesn't call any model. Bring your own agent and route its proposals through the dispatcher.

To adapt it: replace `MockMessagingAdapter` with your platform, replace `ConsoleApproval` with wherever your reviewers already are, and put the registry's state somewhere that survives a restart. Keep three things intact, because the guarantees rest on them: one chokepoint every outbound message passes through, guards that fail closed, and authorization recorded before delivery with the outcome recorded afterward.
