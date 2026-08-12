"""Earned, per-capability autonomy for an agent that talks to real customers.

Start with dispatch.py, then registry.py. Everything else supports those two.
"""

from .adapter import DedupeStore, InboundMessage, MockMessagingAdapter, Proposal
from .approval import ConsoleApproval, Decision, Draft, ScriptedApproval
from .audit import AuditLog, AuditRecord
from .dispatch import Dispatcher, Outcome
from .registry import Capability, PromotionError, Registry, load_registry

__all__ = [
    "AuditLog",
    "AuditRecord",
    "Capability",
    "ConsoleApproval",
    "DedupeStore",
    "Decision",
    "Dispatcher",
    "Draft",
    "InboundMessage",
    "MockMessagingAdapter",
    "Outcome",
    "PromotionError",
    "Proposal",
    "Registry",
    "ScriptedApproval",
    "load_registry",
]
