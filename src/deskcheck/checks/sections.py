from __future__ import annotations

import re
from typing import List

from ..context import Context
from ..findings import Finding

HEADING_RE = re.compile(r"\\(?:section|subsection|paragraph|icmlsection)\*?\s*\{([^}]*)\}")
REFS_RE = re.compile(r"\\bibliography\s*\{|\\printbibliography|\\begin\{thebibliography\}")
APPX_RE = re.compile(r"\\appendix\b|\\begin\{appendices\}")


def run(ctx: Context) -> List[Finding]:
    proj = ctx.project
    if proj is None:
        return []
    text = proj.text
    headings = [(m.start(), m.group(1).strip().lower()) for m in HEADING_RE.finditer(text)]
    refs = REFS_RE.search(text)
    appx = APPX_RE.search(text)
    cut = min([m.start() for m in (refs, appx) if m] or [len(text)])
    out: List[Finding] = []
    for req in ctx.rules.get("required_sections", []):
        pats = [p.lower() for p in req.get("patterns", [req["name"]])]
        hit = next(((pos, h) for pos, h in headings if any(p in h for p in pats)), None)
        src = ctx.source(req.get("source", ""))
        if hit is None:
            out.append(Finding("sections", req.get("severity", "error"),
                               f"Missing required section: {req['name']}.", file=proj.main.name,
                               hint=f"Add \\section*{{{req['name']}}} before the references. {src}".strip()))
            continue
        if req.get("before_references") and hit[0] > cut:
            f, ln = proj.locate(hit[0])
            out.append(Finding("sections", "warning",
                               f"{req['name']} appears after the references/appendix; "
                               "it should come before References.",
                               file=f, line=ln))
    return out
