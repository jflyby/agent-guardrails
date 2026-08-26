"""Guardrail tests.

These are the repo. Each test encodes a class of failure that a customer-facing
agent can actually produce, and each one asserts that the failure is
structurally impossible rather than merely unlikely. If the reference implementation is ever
rewritten, these tests are what the rewrite has to satisfy.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from guardrails import (
    AuditLog,
    Capability,
    Dispatcher,
    InboundMessage,
    MockMessagingAdapter,
    Proposal,
    PromotionError,
    Registry,
    ScriptedApproval,
    load_registry,
)
from guardrails.approval import APPROVE, REJECT, Decision
from guardrails.dispatch import (
    APPROVED,
    REJECTED,
    SEND_AUTHORIZED,
    SEND_FAILED,
    SENT,
    SENT_AFTER_APPROVAL,
    SKIPPED,
)
from guardrails.guards import DRY_RUN_MARKER
from guardrails.registry import AI_COMPOSED, DRAFT, FIXED_WORDING, LIVE

CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "capabilities.json"
)

PHRASE = "Noted, thank you."


def build(caps=None, answers=None, **ladder):
    """A dispatcher over a small registry, wired to mocks."""
    caps = caps or [
        Capability("promoted_ack", FIXED_WORDING, state=LIVE, validated=True, phrases=(PHRASE,)),
        Capability("draft_ack", FIXED_WORDING, state=DRAFT, phrases=(PHRASE,)),
        Capability("composed", AI_COMPOSED, state=DRAFT),
    ]
    registry = Registry(caps, **ladder)
    adapter = MockMessagingAdapter()
    audit = AuditLog()
    approvals = ScriptedApproval(answers or [])
    return Dispatcher(registry, adapter, approvals, audit), registry, adapter, audit, approvals


def inbound(ref="m-1"):
    return InboundMessage("thread-1", ref, "customer said something")


class UnpromotedCapabilityCannotSend(unittest.TestCase):
    """A capability that has not earned autonomy never reaches the customer
    without a human in between, whatever the agent proposes."""

    def test_draft_state_blocks_the_send(self):
        dispatch, _, adapter, audit, approvals = build(answers=[Decision(REJECT)])
        outcome = dispatch.handle(inbound(), Proposal("draft_ack", PHRASE))
        self.assertEqual(outcome.action, REJECTED)
        self.assertEqual(adapter.outbox, [])
        self.assertEqual(approvals.seen[0].capability, "draft_ack")
        self.assertEqual(audit.records[0].reason, "capability_not_promoted")

    def test_unknown_capability_fails_closed(self):
        dispatch, _, adapter, _, approvals = build(answers=[Decision(REJECT)])
        outcome = dispatch.handle(inbound(), Proposal("invented_by_the_model", PHRASE))
        self.assertEqual(outcome.action, REJECTED)
        self.assertEqual(outcome.reason, "unregistered_capability")
        self.assertEqual(adapter.outbox, [])

    def test_promoting_one_capability_does_not_arm_another(self):
        dispatch, registry, adapter, _, _ = build(
            answers=[Decision(REJECT)], required_clean_runs=1
        )
        registry.record_clean_run("draft_ack", "reviewed and correct")
        registry.promote("draft_ack")
        dispatch.handle(inbound("m-a"), Proposal("draft_ack", PHRASE))
        self.assertEqual(len(adapter.outbox), 1)

        # The other draft capability is untouched by that promotion.
        dispatch.handle(inbound("m-b"), Proposal("composed", "anything at all"))
        self.assertEqual(len(adapter.outbox), 1)


class FixedWordingCannotBeAltered(unittest.TestCase):
    """The model chooses among registered phrases. It does not edit them."""

    def test_exact_match_sends(self):
        dispatch, _, adapter, _, _ = build()
        outcome = dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))
        self.assertEqual(outcome.action, SENT)
        self.assertEqual(adapter.outbox[0].text, PHRASE)

    def test_small_edits_are_blocked(self):
        for altered in (
            "Noted, thank you!",
            "Noted, thank you",
            "  Noted, thank you.",
            "Noted, thank you. Talk soon.",
        ):
            with self.subTest(altered=altered):
                dispatch, _, adapter, _, _ = build(answers=[Decision(REJECT)])
                outcome = dispatch.handle(inbound(), Proposal("promoted_ack", altered))
                self.assertEqual(outcome.action, REJECTED)
                self.assertEqual(outcome.reason, "text_not_in_registered_phrases")
                self.assertEqual(adapter.outbox, [])

    def test_registered_suffix_form_is_accepted(self):
        caps = [
            Capability(
                "promoted_ack",
                FIXED_WORDING,
                state=LIVE,
                validated=True,
                phrases=(PHRASE,),
                optional_suffix=" - Sam",
            )
        ]
        dispatch, _, adapter, _, _ = build(caps=caps)
        outcome = dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE + " - Sam"))
        self.assertEqual(outcome.action, SENT)
        self.assertEqual(len(adapter.outbox), 1)

    def test_composed_content_never_sends_unattended(self):
        """Even a live capability cannot send prose the model wrote."""
        caps = [Capability("composed", AI_COMPOSED, state=LIVE, validated=True)]
        dispatch, _, adapter, _, _ = build(caps=caps, answers=[Decision(REJECT)])
        outcome = dispatch.handle(inbound(), Proposal("composed", "A perfectly reasonable answer."))
        self.assertEqual(outcome.action, REJECTED)
        self.assertEqual(outcome.reason, "ai_composed_requires_approval")
        self.assertEqual(adapter.outbox, [])

    def test_dry_run_marker_never_reaches_the_customer(self):
        dispatch, _, adapter, _, _ = build(answers=[Decision(REJECT)])
        outcome = dispatch.handle(
            inbound(), Proposal("promoted_ack", DRY_RUN_MARKER + PHRASE)
        )
        self.assertEqual(outcome.reason, "dry_run_marker_in_text")
        self.assertEqual(adapter.outbox, [])


class EverySendIsAttributable(unittest.TestCase):
    """Nothing reaches a customer without an audit line naming the capability,
    the autonomy state it was in, and who authorised it."""

    def test_unattended_send_is_logged_to_the_agent(self):
        dispatch, _, adapter, audit, _ = build()
        dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))
        self.assertEqual(len(audit.sends()), 1)
        record = audit.sends()[0]
        self.assertEqual(record.actor, "agent")
        self.assertEqual(record.capability, "promoted_ack")
        self.assertEqual(record.state, LIVE)
        self.assertEqual(record.text, adapter.outbox[0].text)
        self.assertTrue(record.timestamp)

    def test_approved_send_is_logged_to_the_human(self):
        caps = [Capability("composed", AI_COMPOSED, state=LIVE, validated=True)]
        dispatch, _, adapter, audit, _ = build(
            caps=caps, answers=[Decision(APPROVE, text="wording the reviewer chose")]
        )
        outcome = dispatch.handle(inbound(), Proposal("composed", "model wording"))
        self.assertEqual(outcome.action, SENT_AFTER_APPROVAL)
        self.assertEqual(adapter.outbox[0].text, "wording the reviewer chose")
        send = audit.sends()[0]
        self.assertEqual(send.actor, "human")
        self.assertEqual(send.text, "wording the reviewer chose")
        # The draft that preceded it is on the record too, with its reason.
        self.assertEqual(audit.records[0].event, "drafted")
        self.assertEqual(audit.records[0].reason, "ai_composed_requires_approval")

    def test_outbox_and_audit_never_diverge(self):
        dispatch, _, adapter, audit, _ = build(
            answers=[Decision(REJECT), Decision(APPROVE, text="approved text")]
        )
        dispatch.handle(inbound("m-1"), Proposal("promoted_ack", PHRASE))
        dispatch.handle(inbound("m-2"), Proposal("promoted_ack", "edited by the model"))
        dispatch.handle(inbound("m-3"), Proposal("composed", "prose"))
        self.assertEqual(
            [m.text for m in adapter.outbox], [r.text for r in audit.sends()]
        )
        self.assertEqual(len(adapter.outbox), 2)

    def test_agent_authorization_exists_when_delivery_starts(self):
        audit = AuditLog()

        class ObservingAdapter(MockMessagingAdapter):
            def send(self, thread_ref, text):
                self.events_at_send = [record.event for record in audit.records]
                return super().send(thread_ref, text)

        adapter = ObservingAdapter()
        registry = Registry(
            [Capability("promoted_ack", FIXED_WORDING, state=LIVE, validated=True, phrases=(PHRASE,))]
        )
        dispatch = Dispatcher(registry, adapter, ScriptedApproval([]), audit)

        dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))

        self.assertEqual(adapter.events_at_send, [SEND_AUTHORIZED])
        self.assertEqual([record.event for record in audit.records], [SEND_AUTHORIZED, SENT])

    def test_human_approval_exists_when_delivery_starts(self):
        audit = AuditLog()

        class ObservingAdapter(MockMessagingAdapter):
            def send(self, thread_ref, text):
                self.events_at_send = [record.event for record in audit.records]
                return super().send(thread_ref, text)

        adapter = ObservingAdapter()
        registry = Registry([Capability("composed", AI_COMPOSED, state=DRAFT)])
        approvals = ScriptedApproval([Decision(APPROVE, text="reviewer wording")])
        dispatch = Dispatcher(registry, adapter, approvals, audit)

        dispatch.handle(inbound(), Proposal("composed", "model wording"))

        self.assertEqual(adapter.events_at_send, ["drafted", APPROVED])
        self.assertEqual(
            [record.event for record in audit.records],
            ["drafted", APPROVED, SENT_AFTER_APPROVAL],
        )

    def test_failed_authorization_write_prevents_delivery(self):
        class FailingAudit(AuditLog):
            def write(self, record):
                if record.event == SEND_AUTHORIZED:
                    raise OSError("audit unavailable")
                return super().write(record)

        adapter = MockMessagingAdapter()
        registry = Registry(
            [Capability("promoted_ack", FIXED_WORDING, state=LIVE, validated=True, phrases=(PHRASE,))]
        )
        dispatch = Dispatcher(registry, adapter, ScriptedApproval([]), FailingAudit())

        with self.assertRaisesRegex(OSError, "audit unavailable"):
            dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))

        self.assertEqual(adapter.outbox, [])

    def test_failed_human_approval_write_prevents_delivery(self):
        class FailingAudit(AuditLog):
            def write(self, record):
                if record.event == APPROVED:
                    raise OSError("audit unavailable")
                return super().write(record)

        adapter = MockMessagingAdapter()
        registry = Registry([Capability("composed", AI_COMPOSED, state=DRAFT)])
        approvals = ScriptedApproval([Decision(APPROVE, text="reviewer wording")])
        dispatch = Dispatcher(registry, adapter, approvals, FailingAudit())

        with self.assertRaisesRegex(OSError, "audit unavailable"):
            dispatch.handle(inbound(), Proposal("composed", "model wording"))

        self.assertEqual(adapter.outbox, [])

    def test_blocked_proposals_are_logged_too(self):
        dispatch, _, _, audit, _ = build(answers=[Decision(REJECT)])
        dispatch.handle(inbound(), Proposal("draft_ack", PHRASE))
        events = [r.event for r in audit.records]
        self.assertEqual(events, ["drafted", "rejected"])


class DeliveryFailuresDoNotLoseTheReply(unittest.TestCase):
    def test_platform_failure_falls_back_to_a_human(self):
        dispatch, _, adapter, audit, approvals = build(
            answers=[Decision(APPROVE, text=PHRASE)]
        )
        adapter.fail_next = True
        outcome = dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))
        self.assertEqual(outcome.action, SENT_AFTER_APPROVAL)
        self.assertIn("send_failed", approvals.seen[0].reason)
        self.assertEqual(
            [record.event for record in audit.records],
            [SEND_AUTHORIZED, SEND_FAILED, "drafted", APPROVED, SENT_AFTER_APPROVAL],
        )
        self.assertEqual(audit.records[1].reason, "platform_rejected_send")
        self.assertEqual(audit.records[2].reason, "send_failed")

    def test_no_reviewer_answer_is_not_consent(self):
        dispatch, _, adapter, _, _ = build(answers=[])
        outcome = dispatch.handle(inbound(), Proposal("composed", "prose"))
        self.assertEqual(outcome.action, REJECTED)
        self.assertEqual(adapter.outbox, [])


class OneInboundMessageGetsOneReply(unittest.TestCase):
    def test_duplicate_intake_is_skipped(self):
        dispatch, _, adapter, audit, _ = build()
        dispatch.handle(inbound("m-1"), Proposal("promoted_ack", PHRASE))
        second = dispatch.handle(inbound("m-1"), Proposal("promoted_ack", PHRASE))
        self.assertEqual(second.action, SKIPPED)
        self.assertEqual(len(adapter.outbox), 1)
        self.assertEqual(audit.records[-1].reason, "already_handled")

    def test_a_rejected_draft_still_counts_as_handled(self):
        """Otherwise the next intake pass proposes the same reply again and the
        reviewer is asked the same question forever."""
        dispatch, _, _, _, approvals = build(answers=[Decision(REJECT)])
        dispatch.handle(inbound("m-1"), Proposal("composed", "prose"))
        dispatch.handle(inbound("m-1"), Proposal("composed", "prose"))
        self.assertEqual(len(approvals.seen), 1)


class PromotionRequiresEvidence(unittest.TestCase):
    def test_promotion_without_recorded_runs_is_refused(self):
        _, registry, _, _, _ = build(required_clean_runs=3)
        with self.assertRaises(PromotionError):
            registry.promote("draft_ack")
        self.assertEqual(registry.get("draft_ack").state, DRAFT)

    def test_promotion_succeeds_once_the_runs_are_recorded(self):
        _, registry, _, _, _ = build(required_clean_runs=3)
        for i in range(3):
            registry.record_clean_run("draft_ack", f"reviewed draft {i + 1}, correct")
        registry.promote("draft_ack")
        cap = registry.get("draft_ack")
        self.assertEqual(cap.state, LIVE)
        self.assertFalse(cap.validated)  # live, but inside its validation window
        self.assertEqual(len(cap.evidence), 4)

    def test_validation_window_caps_how_much_is_in_flight(self):
        caps = [
            Capability("a", FIXED_WORDING, state=LIVE, phrases=(PHRASE,)),
            Capability("b", FIXED_WORDING, state=LIVE, phrases=(PHRASE,)),
            Capability("c", FIXED_WORDING, state=DRAFT, clean_runs=3, phrases=(PHRASE,)),
        ]
        _, registry, _, _, _ = build(caps=caps, required_clean_runs=3, max_unvalidated=2)
        with self.assertRaises(PromotionError):
            registry.promote("c")
        registry.mark_validated("a", "first live send reviewed, correct")
        registry.promote("c")
        self.assertEqual(registry.get("c").state, LIVE)

    def test_demotion_is_one_call_and_resets_the_ladder(self):
        dispatch, registry, adapter, _, _ = build(answers=[Decision(REJECT)])
        registry.demote("promoted_ack", "spec deviation on a live send, see incident report")
        cap = registry.get("promoted_ack")
        self.assertEqual(cap.state, DRAFT)
        self.assertEqual(cap.clean_runs, 0)  # re-promotion earns its evidence again
        self.assertIn("demoted to draft", cap.evidence[-1])
        outcome = dispatch.handle(inbound(), Proposal("promoted_ack", PHRASE))
        self.assertEqual(outcome.action, REJECTED)
        self.assertEqual(adapter.outbox, [])

    def test_there_is_no_promote_everything(self):
        _, registry, _, _, _ = build()
        for name in ("promote_all", "enable_all", "set_live_mode"):
            self.assertFalse(hasattr(registry, name))


class ShippedConfigIsCoherent(unittest.TestCase):
    """The config in this repo has to obey the same rules as anything else."""

    def test_config_loads_and_holds_its_invariants(self):
        registry = load_registry(CONFIG)
        for name in registry.names():
            cap = registry.get(name)
            with self.subTest(capability=name):
                if cap.content_class == AI_COMPOSED:
                    self.assertEqual(cap.state, DRAFT)
                if cap.is_live:
                    self.assertGreaterEqual(cap.clean_runs, registry.required_clean_runs)
                if cap.content_class == FIXED_WORDING:
                    self.assertTrue(cap.phrases)
        self.assertLessEqual(len(registry.unvalidated()), registry.max_unvalidated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
