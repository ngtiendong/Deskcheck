from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional

SEVERITIES = ("error", "warning", "info")


@dataclass
class Finding:
    check: str
    severity: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    hint: Optional[str] = None

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Report:
    venue: str
    findings: List[Finding] = field(default_factory=list)
    extras: dict = field(default_factory=dict)

    def add(self, *items: Finding) -> None:
        self.findings.extend(items)

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    @property
    def ok(self) -> bool:
        return self.count("error") == 0

    def to_dict(self) -> dict:
        return {
            "venue": self.venue,
            "ok": self.ok,
            "summary": {s: self.count(s) for s in SEVERITIES},
            "findings": [f.to_dict() for f in self.findings],
            **self.extras,
        }
