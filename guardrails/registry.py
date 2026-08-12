"""Capability registry: per-capability autonomy state and the promotion ladder.

The central idea of this repo lives in this file. An agent does not have one
"autonomy" setting. Each capability it can perform carries its own state, its
own content class, and its own evidence record. Turning one capability live
says nothing about any other capability.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

# Autonomy states. A capability is either drafting for a human or sending on
# its own. There is no third state, and no global override that promotes
# everything at once.
DRAFT = "draft"
LIVE = "live"

# Content classes. Fixed wording means the outgoing text must exactly match a
# string that a human registered in advance. AI composed means the model wrote
# the text, so a human reads it before a customer does.
FIXED_WORDING = "fixed_wording"
AI_COMPOSED = "ai_composed"

VALID_STATES = (DRAFT, LIVE)
VALID_CONTENT_CLASSES = (FIXED_WORDING, AI_COMPOSED)


class PromotionError(Exception):
    """Raised when a promotion is attempted without meeting the ladder's terms."""


@dataclass
class Capability:
    """One thing the agent can do, with its own autonomy state.

    clean_runs is the count of validated drafts recorded since the last time
    this capability was demoted or promoted. It resets on both, because a
    capability coming back from an incident earns its promotion again from
    zero rather than inheriting credit from before the incident.
    """

    name: str
    content_class: str
    description: str = ""
    state: str = DRAFT
    phrases: Tuple[str, ...] = ()
    optional_suffix: str = ""
    clean_runs: int = 0
    validated: bool = False
    evidence: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.state not in VALID_STATES:
            raise ValueError(f"{self.name}: unknown state {self.state!r}")
        if self.content_class not in VALID_CONTENT_CLASSES:
            raise ValueError(f"{self.name}: unknown content class {self.content_class!r}")
        if self.content_class == FIXED_WORDING and not self.phrases:
            raise ValueError(f"{self.name}: fixed-wording capability has no registered phrases")
        self.phrases = tuple(self.phrases)

    @property
    def is_live(self) -> bool:
        return self.state == LIVE

    def accepted_texts(self) -> frozenset:
        """Every exact string this capability is allowed to send.

        A capability may append one registered suffix, such as a signature, to
        a phrase. Both forms are registered so the send-time comparison stays
        an exact match rather than a fuzzy one. Anything that is not in this
        set is not sendable, which is what makes the set the whole boundary.
        """
        if self.content_class != FIXED_WORDING:
            return frozenset()
        forms = set(self.phrases)
        if self.optional_suffix:
            forms |= {p + self.optional_suffix for p in self.phrases}
        return frozenset(forms)


class Registry:
    """Holds the capabilities and enforces the promotion ladder.

    Two limits are enforced here rather than left to discipline:

    required_clean_runs
        A capability cannot go live until that many drafts of it have been
        reviewed by a human and recorded as correct.

    max_unvalidated
        A cap on how many capabilities may sit live-but-not-yet-validated at
        once. Promotion is refused past that count. This keeps the number of
        things being watched at any moment small enough to actually watch.
    """

    def __init__(
        self,
        capabilities: Iterable[Capability],
        required_clean_runs: int = 3,
        max_unvalidated: int = 2,
    ) -> None:
        self._caps: Dict[str, Capability] = {c.name: c for c in capabilities}
        self.required_clean_runs = required_clean_runs
        self.max_unvalidated = max_unvalidated

    # -- lookup -----------------------------------------------------------

    def get(self, name: str) -> Optional[Capability]:
        """Return the capability, or None. Callers must fail closed on None."""
        return self._caps.get(name)

    def names(self) -> List[str]:
        return sorted(self._caps)

    def live_names(self) -> List[str]:
        return sorted(n for n, c in self._caps.items() if c.is_live)

    def unvalidated(self) -> List[str]:
        """Live capabilities still inside their validation window."""
        return sorted(n for n, c in self._caps.items() if c.is_live and not c.validated)

    # -- the ladder -------------------------------------------------------

    def record_clean_run(self, name: str, note: str) -> Capability:
        """Log one human-reviewed draft that came out correct."""
        cap = self._require(name)
        cap.clean_runs += 1
        cap.evidence.append(f"clean draft {cap.clean_runs}: {note}")
        return cap

    def promote(self, name: str) -> Capability:
        """Move one capability from draft to live.

        Refused unless the evidence exists and the validation window has room.
        Promotion is per capability by design: there is deliberately no
        promote_all, because a single switch that arms every send path is the
        failure this whole model exists to prevent.
        """
        cap = self._require(name)
        if cap.is_live:
            return cap
        if cap.clean_runs < self.required_clean_runs:
            raise PromotionError(
                f"{name}: {cap.clean_runs} recorded clean runs, "
                f"{self.required_clean_runs} required"
            )
        open_windows = self.unvalidated()
        if len(open_windows) >= self.max_unvalidated:
            raise PromotionError(
                f"{name}: {len(open_windows)} capabilities already live and "
                f"unvalidated ({', '.join(open_windows)}); limit is {self.max_unvalidated}"
            )
        cap.state = LIVE
        cap.validated = False
        cap.evidence.append(f"promoted to live on {cap.clean_runs} clean runs")
        return cap

    def mark_validated(self, name: str, note: str) -> Capability:
        """Close a capability's validation window after a live run is checked."""
        cap = self._require(name)
        if not cap.is_live:
            raise PromotionError(f"{name}: not live, nothing to validate")
        cap.validated = True
        cap.evidence.append(f"validation window closed: {note}")
        return cap

    def demote(self, name: str, reason: str) -> Capability:
        """Send one capability back to drafting. One call, no ceremony.

        Demotion is deliberately cheaper than promotion. Promotion needs
        recorded evidence and window room; demotion needs a reason string.
        """
        cap = self._require(name)
        cap.state = DRAFT
        cap.validated = False
        cap.clean_runs = 0
        cap.evidence.append(f"demoted to draft: {reason}")
        return cap

    def _require(self, name: str) -> Capability:
        cap = self._caps.get(name)
        if cap is None:
            raise KeyError(f"unknown capability {name!r}")
        return cap


def load_registry(path: str) -> Registry:
    """Build a registry from the promotion-ladder config file."""
    with open(path) as fh:
        raw = json.load(fh)
    caps = [
        Capability(
            name=entry["name"],
            content_class=entry["content_class"],
            description=entry.get("description", ""),
            state=entry.get("state", DRAFT),
            phrases=tuple(entry.get("phrases", ())),
            optional_suffix=entry.get("optional_suffix", ""),
            clean_runs=entry.get("clean_runs", 0),
            validated=entry.get("validated", False),
            evidence=list(entry.get("evidence", [])),
        )
        for entry in raw["capabilities"]
    ]
    ladder = raw.get("ladder", {})
    return Registry(
        caps,
        required_clean_runs=ladder.get("required_clean_runs", 3),
        max_unvalidated=ladder.get("max_unvalidated", 2),
    )
