"""Send-boundary guards.

Each guard is a small pure function that looks at a proposal and returns a
reason string when the proposal must not be sent unattended, or None when it
may pass. They run in order at one chokepoint, right before the adapter call,
so there is exactly one place in the codebase where a message can go out.

Everything here fails closed. An unknown capability, a missing registration,
or a comparison the guard cannot make all resolve to "draft it for a human",
never to "send it anyway".
"""

from __future__ import annotations

from typing import Optional

from .registry import AI_COMPOSED, FIXED_WORDING, Capability, Registry

# Marker a dry-run harness prepends to proposed text. If it ever survives into
# a real send path, something has crossed a boundary it should not have, so the
# marker itself is treated as a blocking condition rather than stripped.
DRY_RUN_MARKER = "[DRY RUN] "

# Reason codes. Stable strings so the audit log stays greppable and an incident
# report can name the exact guard that fired.
UNREGISTERED = "unregistered_capability"
NOT_PROMOTED = "capability_not_promoted"
AI_COMPOSED_NEVER_UNATTENDED = "ai_composed_requires_approval"
TEXT_NOT_REGISTERED = "text_not_in_registered_phrases"
DRY_RUN_LEAK = "dry_run_marker_in_text"
EMPTY_TEXT = "empty_text"


def check(registry: Registry, capability_name: str, text: str) -> Optional[str]:
    """Return a blocking reason, or None when unattended sending is allowed."""
    cap = registry.get(capability_name)
    if cap is None:
        # Nothing is known about this capability, so nothing about it has been
        # approved. An unrecognised name is the strongest reason to stop.
        return UNREGISTERED
    if not text or not text.strip():
        return EMPTY_TEXT
    if DRY_RUN_MARKER in text:
        return DRY_RUN_LEAK
    if cap.content_class == AI_COMPOSED:
        # Checked before the state check because it is the stronger fact.
        # Promotion never applies to model-written prose: a capability whose
        # words are composed fresh each time cannot be validated by sampling,
        # because the next message is not the one that was checked.
        return AI_COMPOSED_NEVER_UNATTENDED
    if not cap.is_live:
        return NOT_PROMOTED
    if cap.content_class == FIXED_WORDING and text not in cap.accepted_texts():
        # The model picks which registered phrase fits. It does not get to
        # adjust one. An exact-match comparison is what makes that a fact
        # about the system rather than an instruction the model may follow.
        return TEXT_NOT_REGISTERED
    return None


def describe(reason: Optional[str], cap: Optional[Capability] = None) -> str:
    """One human-readable line for the approval channel and the audit log."""
    if reason is None:
        return "cleared for unattended send"
    text = {
        UNREGISTERED: "capability is not in the registry",
        NOT_PROMOTED: "capability is still in draft state",
        AI_COMPOSED_NEVER_UNATTENDED: "content was composed by the model",
        TEXT_NOT_REGISTERED: "text does not match any registered phrase",
        DRY_RUN_LEAK: "dry-run marker found in the outgoing text",
        EMPTY_TEXT: "proposed text is empty",
    }.get(reason, reason)
    if cap is not None:
        return f"{text} ({cap.name}, {cap.state})"
    return text
