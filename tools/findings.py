"""A finding of the curation rules (tools.organism_part, tools.label_rules)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

BLOCKER = "blocker"
WARNING = "warning"


@dataclass
class Finding:
    """One problem, with the 1-based data rows it affects and, where one exists, the value to use instead."""

    rule: str
    level: str
    message: str
    rows: list[int] = field(default_factory=list)
    column: str | None = None
    suggestion: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
