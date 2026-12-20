from __future__ import annotations

import re
from typing import List, Optional

from ..context import Context
from ..findings import Finding
from ..pdf import PdfInfo


def main_body_pages(texts: List[str], stop_headings: List[str]) -> Optional[int]:
    """Number of pages before the first stop heading starts (partial page counts as a page)."""
    pats = [re.compile(r"(^|\n)\s*(?:[A-Z]\.?\s*|\d+\.?\s*)?" + re.escape(h) + r"\s*(\n|$)", re.I)
            for h in stop_headings]
    for idx, t in enumerate(texts):
        best = None
        for p in pats:
            m = p.search(t)
            if m and (best is None or m.start() < best):
                best = m.start()
        if best is not None:
            before = t[:best].strip()
            return idx + (1 if before else 0)
    return None


def run(ctx: Context) -> List[Finding]:
    limit = ctx.rules.get("page_limit", {}).get("main_body")
    if not limit:
        return []
    if ctx.pdf is None:
        return [Finding("pages", "info", "No PDF found, so the page limit was not checked.",
                        hint="Compile the paper or pass --pdf paper.pdf.")]
    info = PdfInfo(ctx.pdf)
    n = main_body_pages(info.page_texts(), ctx.rules["page_limit"].get("stop_headings", ["References"]))
    ctx.extras["main_body_pages"] = n
    ctx.extras["total_pages"] = info.num_pages
    if n is None:
        return [Finding("pages", "warning",
                        f"Could not find where the main body ends ({info.num_pages} pages total).",
                        file=ctx.pdf.name, hint="Make sure References or the Impact Statement has a heading.")]
    if n > limit:
        return [Finding("pages", "error", f"Main body is {n} pages; the limit is {limit}.", file=ctx.pdf.name,
                        hint=f"Over-length papers are rejected without review. {ctx.source('author_instructions')}")]
    return [Finding("pages", "info", f"Main body is {n}/{limit} pages.", file=ctx.pdf.name)]
