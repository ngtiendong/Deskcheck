from __future__ import annotations

import re
from typing import List

from ..context import Context
from ..findings import Finding
from ..latex import find_package
from ..pdf import PdfInfo

LETTER = (612.0, 792.0)
A4 = (595.28, 841.89)


def run(ctx: Context) -> List[Finding]:
    out: List[Finding] = []
    style = ctx.rules.get("style", {})
    proj = ctx.project
    if proj is not None and style.get("package"):
        pkg = style["package"]
        m = find_package(proj.text, pkg)
        required = style.get("required_options", [])
        options = f"[{','.join(required)}]" if required else ""
        hint = f"Use \\usepackage{options}{{{pkg}}} for submission."
        if not m:
            source = ctx.source("style_files") or ctx.source("author_instructions")
            out.append(Finding("style", "error", f"Style package '{pkg}' is not loaded.",
                               file=proj.main.name,
                               hint=f"Use the official style files: {source}"))
        else:
            opts = [o.strip() for o in (m.group(2) or "").split(",") if o.strip()]
            f, ln = proj.locate(m.start())
            forbidden = [opt for opt in style.get("forbidden_options", []) if opt in opts]
            for bad in forbidden:
                reason = "it is for camera-ready only" if bad == "accepted" else "it cannot be used for review"
                out.append(Finding("style", "error",
                                   f"\\usepackage[{bad}]{{{pkg}}} prints author names; {reason}.",
                                   file=f, line=ln, hint=hint))
            for option in required:
                if option not in opts and not forbidden:
                    out.append(Finding("style", "error",
                                       f"\\usepackage{{{pkg}}} without [{option}] builds the camera-ready version "
                                       "(author names shown, no line numbers).",
                                       file=f, line=ln, hint=hint))
        for m in re.finditer(r"\\documentclass\s*\[([^\]]*)\]", proj.text):
            if "a4paper" in m.group(1) and ctx.rules.get("paper_size") == "letter":
                f, ln = proj.locate(m.start())
                out.append(Finding("style", "error", "Document class uses a4paper; the venue requires US letter.",
                                   file=f, line=ln))
            if "letterpaper" in m.group(1) and ctx.rules.get("paper_size") == "a4":
                f, ln = proj.locate(m.start())
                out.append(Finding("style", "warning", "Document class asks for letterpaper; the venue requires A4.",
                                   file=f, line=ln, hint="Remove letterpaper and check the PDF page size."))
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
    paper_size = ctx.rules.get("paper_size")
    if ctx.pdf is not None and paper_size in ("letter", "a4"):
        expected, label = (LETTER, "US letter") if paper_size == "letter" else (A4, "A4")
        sizes = PdfInfo(ctx.pdf).page_sizes_pt()
        wrong = [i + 1 for i, (w, h) in enumerate(sizes)
                 if abs(w - expected[0]) > 2 or abs(h - expected[1]) > 2]
        if wrong:
            w, h = sizes[wrong[0] - 1]
            kind = f"{w:.0f}x{h:.0f}pt"
            for size, name in ((A4, "A4"), (LETTER, "US letter")):
                if abs(w - size[0]) < 2 and abs(h - size[1]) < 2:
                    kind = name
            out.append(Finding("style", "error",
                               f"{len(wrong)} page(s) are not {label} (page {wrong[0]} is {kind}).",
                               file=ctx.pdf.name))
    return out
