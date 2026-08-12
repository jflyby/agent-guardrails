"""Approval channel: how a draft reaches a human and how the answer comes back.

The production system this pattern comes from used a chat app. The shape that
matters is not the transport, it is that a draft is a message with an identity,
the human's reply is bound to that identity, and the binding is what closes the
loop in the audit log. A console prompt has the same shape and needs no setup.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

APPROVE = "approve"
REJECT = "reject"


@dataclass
class Decision:
    action: str  # approve | reject
    text: Optional[str] = None  # the text the human approved, verbatim
    note: str = ""


@dataclass
class Draft:
    capability: str
    thread_ref: str
    message_ref: str
    text: str
    reason: str  # which guard sent this to a human
    inbound_text: str = ""


class ApprovalChannel:
    """Base interface. A real one would post to chat and await a reply."""

    def request(self, draft: Draft) -> Decision:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleApproval(ApprovalChannel):
    """Prints the draft and reads a decision from stdin."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        self._read = reader

    def request(self, draft: Draft) -> Decision:
        print()
        print(f"  draft for approval [{draft.capability}] held because: {draft.reason}")
        if draft.inbound_text:
            print(f"  customer said: {draft.inbound_text}")
        print(f"  proposed reply: {draft.text}")
        answer = self._read("  send it? [y/N] ").strip().lower()
        if answer in ("y", "yes"):
            return Decision(action=APPROVE, text=draft.text, note="approved at console")
        return Decision(action=REJECT, note="declined at console")


class ScriptedApproval(ApprovalChannel):
    """Non-interactive channel for the demo and the tests.

    Answers are consumed in order. Running out of answers rejects, because a
    silent approval queue must never resolve as consent.
    """

    def __init__(self, answers: Optional[List[Decision]] = None) -> None:
        self.answers = list(answers or [])
        self.seen: List[Draft] = []

    def request(self, draft: Draft) -> Decision:
        self.seen.append(draft)
        if not self.answers:
            return Decision(action=REJECT, note="no reviewer answer available")
        return self.answers.pop(0)
