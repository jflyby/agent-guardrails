"""Mock messaging adapter.

Stands in for whatever real platform the agent talks to. The point of keeping
it mock is that the guardrails, not the platform, are what this repo is about,
and a reader can run the whole thing without credentials or a customer.

The interface is deliberately small: one send call that returns whether the
platform confirmed delivery. Real adapters fail sometimes, so this one can be
told to fail, and the dispatcher has to handle that without losing the reply.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class OutboundMessage:
    thread_ref: str
    text: str


class MockMessagingAdapter:
    """Collects sends in an outbox instead of contacting anyone."""

    def __init__(self, fail_next: bool = False) -> None:
        self.outbox: List[OutboundMessage] = []
        self.fail_next = fail_next

    def send(self, thread_ref: str, text: str) -> bool:
        """Return True when the platform confirmed the send."""
        if self.fail_next:
            self.fail_next = False
            return False
        self.outbox.append(OutboundMessage(thread_ref=thread_ref, text=text))
        return True


@dataclass
class InboundMessage:
    """A customer message the agent is reacting to."""

    thread_ref: str
    message_ref: str
    text: str


@dataclass
class Proposal:
    """What the agent decided to do about an inbound message."""

    capability: str
    text: str
    rationale: str = ""


@dataclass
class DedupeStore:
    """Remembers which inbound messages have already been acted on.

    Two intake paths (a webhook and a polling loop, say) will sometimes see the
    same message. Without this, the customer gets two replies to one question,
    which reads as a broken system even when every other guardrail held.
    """

    seen: set = field(default_factory=set)

    def already_handled(self, message_ref: str) -> bool:
        return message_ref in self.seen

    def mark_handled(self, message_ref: str) -> None:
        self.seen.add(message_ref)
