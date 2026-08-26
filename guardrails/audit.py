"""Audit log: authorization before delivery, outcome after delivery.

Every outbound attempt has an authorization or approval record before it
reaches the adapter, followed by its confirmed outcome. Blocks and human review
decisions land here too. An action nobody can attribute afterwards is the same
problem as an action nobody authorized.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import List, Optional


@dataclass
class AuditRecord:
    event: str  # send_authorized | approved | sent | send_failed | drafted | rejected | skipped
    capability: str
    state: str  # the capability's autonomy state at decision time
    content_class: str
    actor: str  # agent | human
    thread_ref: str
    message_ref: str  # the inbound message this responds to
    text: Optional[str] = None
    reason: Optional[str] = None  # why it was blocked or drafted
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


@dataclass
class AuditLog:
    """Append-only record. Keeps records in memory and optionally on disk."""

    path: Optional[str] = None
    records: List[AuditRecord] = field(default_factory=list)

    def write(self, record: AuditRecord) -> AuditRecord:
        self.records.append(record)
        if self.path:
            with open(self.path, "a") as fh:
                fh.write(json.dumps(asdict(record)) + "\n")
        return record

    def for_message(self, message_ref: str) -> List[AuditRecord]:
        return [r for r in self.records if r.message_ref == message_ref]

    def sends(self) -> List[AuditRecord]:
        """Every record that corresponds to text actually leaving the system."""
        return [r for r in self.records if r.event in ("sent", "sent_after_approval")]
