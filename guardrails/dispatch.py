"""The dispatcher: the single place a message can leave the system.

Read this file to understand the whole model. Everything the agent proposes
arrives at handle(), and handle() has exactly three outcomes: the proposal is
sent unattended because its capability earned that, or it becomes a draft a
human decides on, or it is dropped as a duplicate. There is no fourth path and
no way around this function, which is the property the tests protect.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import guards
from .adapter import DedupeStore, InboundMessage, MockMessagingAdapter, Proposal
from .approval import APPROVE, ApprovalChannel, Draft
from .audit import AuditLog, AuditRecord
from .registry import Registry

SENT = "sent"
SENT_AFTER_APPROVAL = "sent_after_approval"
SEND_AUTHORIZED = "send_authorized"
APPROVED = "approved"
SEND_FAILED = "send_failed"
REJECTED = "rejected"
SKIPPED = "skipped"


@dataclass
class Outcome:
    action: str  # sent | sent_after_approval | rejected | skipped
    reason: Optional[str] = None
    text: Optional[str] = None


class Dispatcher:
    def __init__(
        self,
        registry: Registry,
        adapter: MockMessagingAdapter,
        approvals: ApprovalChannel,
        audit: AuditLog,
        dedupe: Optional[DedupeStore] = None,
    ) -> None:
        self.registry = registry
        self.adapter = adapter
        self.approvals = approvals
        self.audit = audit
        self.dedupe = dedupe or DedupeStore()

    def handle(self, inbound: InboundMessage, proposal: Proposal) -> Outcome:
        cap = self.registry.get(proposal.capability)
        state = cap.state if cap else "unregistered"
        content_class = cap.content_class if cap else "unknown"

        def record(event: str, actor: str, text: Optional[str], reason: Optional[str]) -> None:
            self.audit.write(
                AuditRecord(
                    event=event,
                    capability=proposal.capability,
                    state=state,
                    content_class=content_class,
                    actor=actor,
                    thread_ref=inbound.thread_ref,
                    message_ref=inbound.message_ref,
                    text=text,
                    reason=reason,
                )
            )

        if self.dedupe.already_handled(inbound.message_ref):
            record(SKIPPED, "agent", None, "already_handled")
            return Outcome(action=SKIPPED, reason="already_handled")

        reason = guards.check(self.registry, proposal.capability, proposal.text)

        if reason is None:
            record(SEND_AUTHORIZED, "agent", proposal.text, None)
            if self.adapter.send(inbound.thread_ref, proposal.text):
                self.dedupe.mark_handled(inbound.message_ref)
                record(SENT, "agent", proposal.text, None)
                return Outcome(action=SENT, text=proposal.text)
            record(SEND_FAILED, "agent", proposal.text, "platform_rejected_send")
            # A platform failure must not silently drop the reply. It falls
            # through to a human on the same path a blocked proposal takes.
            reason = "send_failed"

        return self._to_human(inbound, proposal, reason, record)

    def _to_human(self, inbound, proposal, reason, record) -> Outcome:
        record("drafted", "agent", proposal.text, reason)
        decision = self.approvals.request(
            Draft(
                capability=proposal.capability,
                thread_ref=inbound.thread_ref,
                message_ref=inbound.message_ref,
                text=proposal.text,
                reason=guards.describe(reason, self.registry.get(proposal.capability)),
                inbound_text=inbound.text,
            )
        )
        self.dedupe.mark_handled(inbound.message_ref)

        if decision.action != APPROVE:
            record(REJECTED, "human", proposal.text, decision.note or reason)
            return Outcome(action=REJECTED, reason=reason)

        # The human is the authority here, so the approved text goes out as
        # written even when it differs from what the agent proposed. The audit
        # line names them as the actor, which is the point of asking.
        text = decision.text if decision.text is not None else proposal.text
        record(APPROVED, "human", text, reason)
        if not self.adapter.send(inbound.thread_ref, text):
            record(SEND_FAILED, "human", text, "send_failed_after_approval")
            return Outcome(action=REJECTED, reason="send_failed_after_approval")
        record(SENT_AFTER_APPROVAL, "human", text, reason)
        return Outcome(action=SENT_AFTER_APPROVAL, reason=reason, text=text)
