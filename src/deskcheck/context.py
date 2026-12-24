from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .latex import Project


@dataclass
class Context:
    rules: dict
    project: Optional[Project] = None
    pdf: Optional[Path] = None
    network: bool = True
    fetch: Optional[object] = None   # injectable HTTP getter (tests)
    check_authors: bool = False      # --check-authors (experimental)
    extras: dict = field(default_factory=dict)

    def source(self, key: str) -> str:
        return self.rules.get("sources", {}).get(key, "")
