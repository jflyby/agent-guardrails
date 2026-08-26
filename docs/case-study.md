# From Useful Drafts to Earned Autonomy

## The operating problem

I built a customer-messaging agent for a small hospitality business. The agent could classify incoming messages and propose replies, but the useful version of the system needed to do more than generate good text. It needed to reduce routine review without allowing confidence earned in one situation to spread silently into situations nobody had evaluated.

A single autonomy switch could not express that distinction. An agent might handle dozens of routine acknowledgments correctly and still have no earned basis for sending a refund response, interpreting a policy exception, or composing new language without review.

The unit of autonomy therefore became the capability, not the agent.

## The starting design

Every capability began in draft mode. The agent proposed a reply, and a person approved, edited, or declined it. Review outcomes were recorded separately for each capability.

This made the system safe enough to observe in real use, but observation alone was not the goal. The design needed a controlled path for removing repetitive review only after a narrowly defined behavior had earned it.

## The failure that changed the design

A live capability once sent a message earlier than intended after the model “improved” wording that was supposed to remain fixed.

That incident exposed a weak boundary: telling a model to preserve exact wording is an instruction, not an enforcement mechanism. The system needed to verify the outgoing text at the last possible point before delivery.

The corrected design compares every fixed-wording response against a human-registered set at the send boundary. Any change in wording, punctuation, or added closing fails the comparison and returns the message to human review.

The incident also changed how demotion works. A demoted capability loses its prior review history because the incident makes that evidence unreliable. If the capability returns, it starts the promotion process again.

## The resulting control model

Each capability has:

1. A named action boundary
2. Its own draft or live state
3. A content class that determines whether autonomy is even possible
4. A review record tied only to that capability
5. A defined promotion decision
6. An immediate demotion path

Fixed-wording capabilities may become live after enough correct reviews. AI-composed capabilities always require a person because yesterday’s good output cannot validate a new sentence generated today.

Every proposed action passes through one dispatcher. The dispatcher checks the capability, state, content class, exact wording where required, and delivery conditions. Unknown or unsupported situations fail closed.

## How I tested it

The test suite is organized around operational guarantees rather than code coverage alone. It verifies that:

- An unpromoted capability cannot send
- Confidence earned by one capability cannot activate another
- Unregistered actions fail closed
- AI-composed text never sends unattended
- Fixed wording cannot drift
- No reviewer response is not treated as consent
- Two intake paths cannot produce duplicate replies
- Delivery failure returns control to a person
- Promotion requires recorded evidence
- Demotion is immediate and resets the evidence ladder
- Authorization exists before delivery begins
- A failed authorization write prevents delivery
- Audit records and sent messages cannot diverge

The tests express the operating contract. A future implementation can change internally without weakening those guarantees.

## Why this matters in regulated operations

The same design question appears in financial-crime and compliance work: which AI-supported actions are advisory, which may prepare a draft, which require human judgment, and which narrow actions can become autonomous after evidence shows they behave correctly?

Examples include information requests, alert enrichment, draft case narratives, escalation recommendations, quality-control checks, and evidence retention. These actions should not inherit one shared permission simply because they sit inside the same workflow.

The transferable pattern is:

- Define the action narrowly
- Keep judgment with a person where outputs remain open-ended
- Require reviewed evidence before removing approval
- Enforce important constraints in code at the action boundary
- Record authorization before the external action and its outcome afterward
- Make retreat faster than promotion
- Turn incidents into controls and tests that apply across the system

## What this project demonstrates

This repository is not an AML product and does not call an AI model. It is a small reference implementation of the operating controls around an agent.

It demonstrates how I approach AI work: start with the real decision, define who owns it, observe the system in production, convert failures into enforceable boundaries, and expand autonomy only where the evidence supports it.
