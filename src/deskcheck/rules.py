from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import List

import yaml


def available_venues() -> List[str]:
    root = resources.files("deskcheck") / "rules"
    return sorted(p.name[:-5] for p in root.iterdir() if p.name.endswith(".yaml"))


def load_rules(venue: str) -> dict:
    """Load a venue by id (e.g. icml2027) or from a path to a YAML file."""
    path = Path(venue)
    if path.suffix in (".yaml", ".yml") and path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        res = resources.files("deskcheck") / "rules" / f"{venue}.yaml"
        if not res.is_file():
            raise SystemExit(f"Unknown venue '{venue}'. Available: {', '.join(available_venues())}")
        text = res.read_text(encoding="utf-8")
    rules = yaml.safe_load(text)
    rules.setdefault("sources", {})
    return rules
