from __future__ import annotations

import re
from typing import List

from ..context import Context
from ..findings import Finding
from ..pdf import PdfInfo

LETTER = (612.0, 792.0)
A4 = (595.28, 841.89)


def run(ctx: Context) -> List[Finding]:
    out: List[Finding] = []
    style = ctx.rules.get("style", {})
    proj = ctx.project
    if proj is not None and style.get("package"):
        pkg = style["package"]
        pat = re.compile(r"\\usepackage\s*(\[([^\]]*)\])?\s*\{[^}]*\b" + re.escape(pkg) + r"\b[^}]*\}")
        m = pat.search(proj.text)
        if not m:
            out.append(Finding("style", "error", f"Style package '{pkg}' is not loaded.",
                               file=proj.main.name,
                               hint=f"Use the official style files: {ctx.source('author_instructions')}"))
        else:
            opts = [o.strip() for o in (m.group(2) or "").split(",") if o.strip()]
            f, ln = proj.locate(m.start())
            for bad in style.get("forbidden_options", []):
                if bad in opts:
                    out.append(Finding("style", "error",
                                       f"\\usepackage[{bad}]{{{pkg}}} prints author names; "
                                       "it is for camera-ready only.",
                                       file=f, line=ln, hint=f"Use \\usepackage{{{pkg}}} for submission."))
        for m in re.finditer(r"\\documentclass\s*\[([^\]]*)\]", proj.text):
            if "a4paper" in m.group(1) and ctx.rules.get("paper_size") == "letter":
                f, ln = proj.locate(m.start())
                out.append(Finding("style", "error", "Document class uses a4paper; the venue requires US letter.",
                                   file=f, line=ln))
        for m in re.finditer(r"\\usepackage\s*(\[[^\]]*\])?\s*\{geometry\}|\\(?:new)?geometry\s*\{", proj.text):
            f, ln = proj.locate(m.start())
            out.append(Finding("style", "warning", "geometry changes page margins set by the style file.",
                               file=f, line=ln, hint="Margin changes are a common desk-reject reason."))
            break
        shrink = [m for m in re.finditer(r"\\vspace\*?\s*\{\s*-\s*([0-9.]+)\s*(pt|em|ex|mm|cm|in)", proj.text)]
        if len(shrink) >= 5:
            f, ln = proj.locate(shrink[0].start())
            out.append(Finding("style", "warning",
                               f"{len(shrink)} negative \\vspace commands; heavy space squeezing can be flagged as "
                               "a format violation.", file=f, line=ln))
        for m in re.finditer(r"\\(?:renewcommand|setlength)\s*\{?\\(baselinestretch|textheight|textwidth|"
                             r"oddsidemargin|topmargin|columnsep)\}?", proj.text):
            f, ln = proj.locate(m.start())
            out.append(Finding("style", "warning", f"Changes \\{m.group(1)}, which the style file fixes.",
                               file=f, line=ln))
    if ctx.pdf is not None and ctx.rules.get("paper_size") == "letter":
        sizes = PdfInfo(ctx.pdf).page_sizes_pt()
        bad = [i + 1 for i, (w, h) in enumerate(sizes)
               if abs(w - LETTER[0]) > 2 or abs(h - LETTER[1]) > 2]
        if bad:
            w, h = sizes[bad[0] - 1]
            kind = "A4" if abs(w - A4[0]) < 2 and abs(h - A4[1]) < 2 else f"{w:.0f}x{h:.0f}pt"
            out.append(Finding("style", "error", f"{len(bad)} page(s) are not US letter (page {bad[0]} is {kind}).",
                               file=ctx.pdf.name))
    return out
