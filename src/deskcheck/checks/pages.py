from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from ..context import Context
from ..findings import Finding
from ..pdf import PdfInfo


def main_body_pages(texts: List[str], stop_headings: List[str]) -> Optional[int]:
    """Number of pages before the first stop heading starts (partial page counts as a page)."""
    # In review mode (ACL/ARR) the margin line number is extracted on the heading's line:
    # "Limitations 573" or "573 Limitations". Allow one such number on either side, nothing else.
    pats = [re.compile(r"(^|\n)[ \t]*(?:\d{1,4}[ \t]+)?(?:[A-Z]\.?[ \t]*|\d+\.?[ \t]*)?" + re.escape(h)
                       + r"(?:[ \t]+\d{1,4})?[ \t]*(\n|$)", re.I)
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


def _read_artifact(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _stop_page(aux: str, stop_headings: List[str]) -> Optional[int]:
    headings = {h.strip().casefold() for h in stop_headings}
    pages = []
    for line in aux.splitlines():
        line = re.sub(r"\\numberline\s*\{[^{}]*\}", "", line)
        toc = re.match(
            r"\s*\\@writefile\s*\{toc\}\s*\{\s*\\contentsline\s*\{section\}\s*\{([^{}]*)\}\s*\{(\d+)\}",
            line,
        )
        if toc:
            title, page = toc.groups()
        else:
            # Hyperref adds the heading after the label number and page.
            label = re.match(r"\s*\\newlabel\s*\{([^{}]*)\}\s*\{\{[^{}]*\}\{(\d+)\}(?:\{([^{}]*)\})?", line)
            if not label:
                continue
            key, page, title = label.groups()
            title = title or key
        if title.strip().casefold() in headings:
            pages.append(int(page))
    return min(pages, default=None)


def _without_pdf(ctx: Context, limit: int, stop_headings: List[str]) -> Finding:
    unavailable = Finding("pages", "info", "No PDF found, so the page limit was not checked.",
                          hint="Compile the paper or pass --pdf paper.pdf.")
    if ctx.project is None:
        return unavailable

    log = ctx.project.main.with_suffix(".log")
    # TeX can wrap the output summary even in the middle of a word or number.
    summary = "".join(_read_artifact(log).splitlines())
    match = re.search(r"Output written on .*?\.pdf\s*\((\d+)\s+pages?\b", summary)
    if not match:
        return unavailable

    total = int(match.group(1))
    aux = ctx.project.main.with_suffix(".aux")
    page = _stop_page(_read_artifact(aux), stop_headings)
    if page is None:
        return Finding("pages", "info", f"No PDF found; from {log.name} there are {total} pages total.")

    message = (
        f"No PDF found; from {log.name}/{aux.name} the main body ends "
        f"around page {page} of {total} (limit {limit})."
    )
    if page > limit:
        return Finding("pages", "warning", message, hint="Compile the PDF and re-run for an exact check.")
    return Finding("pages", "info", message)


def run(ctx: Context) -> List[Finding]:
    limit = ctx.rules.get("page_limit", {}).get("main_body")
    if not limit:
        return []
    stop_headings = ctx.rules["page_limit"].get("stop_headings", ["References"])
    if ctx.pdf is None:
        return [_without_pdf(ctx, limit, stop_headings)]
    info = PdfInfo(ctx.pdf)
    n = main_body_pages(info.page_texts(), stop_headings)
    ctx.extras["main_body_pages"] = n
    ctx.extras["total_pages"] = info.num_pages
    if n is None:
        return [Finding("pages", "warning",
                        f"Could not find where the main body ends ({info.num_pages} pages total).",
                        file=ctx.pdf.name,
                        hint=f"Use a standalone heading such as {' or '.join(stop_headings[:2])}.")]
    if n > limit:
        return [Finding("pages", "error", f"Main body is {n} pages; the limit is {limit}.", file=ctx.pdf.name,
                        hint="Over-length papers are rejected without review. "
                             f"{ctx.source('author_instructions') or ctx.source('arr_cfp')}")]
    return [Finding("pages", "info", f"Main body is {n}/{limit} pages.", file=ctx.pdf.name)]
