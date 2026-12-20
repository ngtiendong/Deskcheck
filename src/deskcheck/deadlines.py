from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional


def _parse(s: str) -> datetime:
    s = str(s)
    if "T" not in s:
        s += "T23:59:00-12:00"   # AoE end of day
    return datetime.fromisoformat(s)


def upcoming(rules: dict, now: Optional[datetime] = None) -> List[dict]:
    now = now or datetime.now(timezone.utc)
    out = []
    for d in rules.get("deadlines", []):
        when = _parse(d["date"])
        delta = when - now
        out.append({"name": d["name"], "date": when.isoformat(), "days_left": delta.days,
                    "passed": delta.total_seconds() < 0})
    return out
