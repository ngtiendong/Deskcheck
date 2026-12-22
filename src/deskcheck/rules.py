from __future__ import annotations

from copy import deepcopy
from functools import cache
from importlib import resources
from pathlib import Path
from typing import List, Optional

import yaml

from .latex import find_package


def available_venues() -> List[str]:
    root = resources.files("deskcheck") / "rules"
    return sorted(p.name[:-5] for p in root.iterdir() if p.name.endswith(".yaml"))


def load_rules(venue: str) -> dict:
    """Load a venue by id (e.g. icml2027) or from a path to a YAML file."""
    path = Path(venue)
    if path.suffix in (".yaml", ".yml") and path.exists():
        rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    else:
        # Callers can adjust nested limits for --short without changing the cache.
        rules = deepcopy(_packaged_rules(venue))
    rules.setdefault("sources", {})
    return rules


@cache
def _packaged_rules(venue: str) -> dict:
    res = resources.files("deskcheck") / "rules" / f"{venue}.yaml"
    if not res.is_file():
        raise SystemExit(f"Unknown venue '{venue}'. Available: {', '.join(available_venues())}")
    return yaml.safe_load(res.read_text(encoding="utf-8"))


def detect_venue(text: str) -> Optional[str]:
    """Return the venue id only when exactly one packaged style matches."""
    matches = []
    for venue in available_venues():
        package = _packaged_rules(venue).get("style", {}).get("package")
        if package and find_package(text, package):
            matches.append(venue)
    return matches[0] if len(matches) == 1 else None
