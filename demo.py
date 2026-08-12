"""Runnable demo: the same agent, four messages, four different outcomes.

    python demo.py            interactive, you approve the drafts
    python demo.py --auto     non-interactive, canned approvals

Nothing leaves this process. The messaging adapter is a mock with an outbox.
"""

from __future__ import annotations

import os
import sys

from guardrails import (
    AuditLog,
    ConsoleApproval,
    Decision,
    Dispatcher,
    InboundMessage,
    MockMessagingAdapter,
    Proposal,
    ScriptedApproval,
    load_registry,
)
from guardrails.approval import APPROVE, REJECT

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "capabilities.json")

SCENARIOS = [
    (
        "a promoted capability sends on its own",
        InboundMessage("thread-1", "m-1", "Just confirming we got the booking details."),
        Proposal("receipt_ack", "Noted, thank you.", "no answer needed"),
    ),
    (
        "the same capability, wording the model altered",
        InboundMessage("thread-2", "m-2", "Confirming, thanks."),
        Proposal("receipt_ack", "Noted, thank you so much!", "no answer needed"),
    ),
    (
        "a capability still earning its promotion",
        InboundMessage("thread-3", "m-3", "We should get in around 7pm."),
        Proposal("arrival_window_ack", "Thanks for the timing update, we will be ready.", "arrival time"),
    ),
    (
        "model-composed prose, which never sends unattended",
        InboundMessage("thread-4", "m-4", "Is there somewhere to park a second car?"),
        Proposal("question_answer", "Yes, there is room for two cars beside the gate.", "question"),
    ),
]


def main() -> int:
    auto = "--auto" in sys.argv
    registry = load_registry(CONFIG)
    adapter = MockMessagingAdapter()
    audit = AuditLog()
    approvals = (
        ScriptedApproval(
            [
                Decision(REJECT, note="wording was not the registered phrase"),
                Decision(APPROVE, text="Thanks for the timing update, we will be ready.", note="reads right"),
                Decision(APPROVE, text="Yes, there is room for two cars beside the gate.", note="checked against the reference material"),
            ]
        )
        if auto
        else ConsoleApproval()
    )
    dispatch = Dispatcher(registry, adapter, approvals, audit)

    print("live capabilities:", ", ".join(registry.live_names()) or "none")
    print("everything else drafts for a human.")

    for title, inbound, proposal in SCENARIOS:
        print(f"\n== {title}")
        outcome = dispatch.handle(inbound, proposal)
        print(f"   outcome: {outcome.action}" + (f" ({outcome.reason})" if outcome.reason else ""))

    print("\n== outbox")
    for message in adapter.outbox:
        print(f"   {message.thread_ref}: {message.text}")

    print("\n== audit trail")
    for record in audit.records:
        print(
            f"   {record.event:<20} {record.capability:<20} by {record.actor:<6}"
            f" {record.reason or ''}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
