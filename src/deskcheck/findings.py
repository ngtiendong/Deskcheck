from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional
from urllib.parse import quote

from . import __version__

SEVERITIES = ("error", "warning", "info")


def _escape(value: str, *, prop: bool = False) -> str:
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if prop:
        value = value.replace(",", "%2C").replace(":", "%3A")
    return value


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

    @property
    def full_message(self) -> str:
        return f"{self.message} — {self.hint}" if self.hint else self.message

    def annotation(self) -> str:
        command = "notice" if self.severity == "info" else self.severity
        props = []
        if self.file:
            props.append(f"file={_escape(self.file, prop=True)}")
        if self.line is not None:
            props.append(f"line={self.line}")
        props.append(f"title=deskcheck [{_escape(self.check, prop=True)}]")
        return f"::{command} {','.join(props)}::{_escape(self.full_message)}"

    def sarif_result(self) -> dict:
        result = {
            "ruleId": self.check,
            "level": "note" if self.severity == "info" else self.severity,
            "message": {"text": self.full_message},
        }
        if self.file:
            location = {"artifactLocation": {"uri": quote(self.file)}}
            if self.line is not None:
                location["region"] = {"startLine": self.line}
            result["locations"] = [{"physicalLocation": location}]
        return result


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

    def to_github(self) -> str:
        lines = [f.annotation() for f in self.findings]
        lines.append(f"{self.count('error')} error(s), {self.count('warning')} warning(s)")
        return "\n".join(lines)

    def to_sarif(self) -> dict:
        driver = {
            "name": "deskcheck",
            "version": __version__,
            "informationUri": "https://github.com/ngtiendong/Deskcheck",
            "rules": [{"id": check} for check in sorted({f.check for f in self.findings})],
        }
        return {
            "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "version": "2.1.0",
            "runs": [{"tool": {"driver": driver}, "results": [f.sarif_result() for f in self.findings]}],
        }
