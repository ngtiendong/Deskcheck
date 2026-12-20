"""Hidden text and prompt injection in the LaTeX source.

Scans the source only. Venues watermark reviewer PDFs with hidden prompts of
their own, so this tool deliberately does not scan or strip PDFs."""
from __future__ import annotations

import re
from typing import List

from ..context import Context
from ..findings import Finding

INJECTION_RE = re.compile(
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above) (?:instructions|prompts?)"
    r"|(?:give|write|output|provide) (?:a |only )?(?:positive|favou?rable|glowing) review"
    r"|(?:you are|as) an? (?:ai|llm|language model|reviewer)\b.*\b(?:must|should|recommend)"
    r"|recommend (?:strong )?accept(?:ance)?"
    r"|do not (?:highlight|mention) any (?:negatives|weaknesses)"
    r"|for llm reviewers?|llm reviewers?:",
    re.I,
)
INVISIBLE_RE = re.compile(
    r"\\(?:textcolor|color)\s*\{\s*(?:white|bg|background)\s*\}"
    r"|\\color\s*\[\s*(?:rgb|RGB|gray)\s*\]\s*\{\s*(?:1\s*,\s*1\s*,\s*1|255\s*,\s*255\s*,\s*255|1)\s*\}"
    r"|\\fontsize\s*\{\s*0*\.?0*[0-1](?:\.\d+)?\s*(?:pt)?\s*\}"
    r"|\\scalebox\s*\{\s*0?\.0\d*\s*\}"
    r"|\\resizebox\s*\{\s*0(?:pt|mm)?\s*\}"
    r"|\\pdfliteral|\\opacity|\\transparent\s*\{\s*0(?:\.0+)?\s*\}",
)
WHITE_DEF_RE = re.compile(r"\\definecolor\s*\{([^}]+)\}\s*\{(?:rgb|RGB|HTML|gray)\}\s*\{\s*(1\s*,\s*1\s*,\s*1|"
                          r"255\s*,\s*255\s*,\s*255|FFFFFF|1)\s*\}", re.I)


def run(ctx: Context) -> List[Finding]:
    proj = ctx.project
    if proj is None:
        return []
    out: List[Finding] = []
    text = proj.text
    white_names = [m.group(1).strip() for m in WHITE_DEF_RE.finditer(text)]
    inv = INVISIBLE_RE
    if white_names:
        names = "|".join(re.escape(n) for n in white_names)
        inv = re.compile(INVISIBLE_RE.pattern + r"|\\(?:textcolor|color)\s*\{\s*(?:" + names + r")\s*\}")
    for m in inv.finditer(text):
        f, ln = proj.locate(m.start())
        if any(x.file == f and x.line == ln for x in out):
            continue
        snippet = text[m.start(): m.start() + 90].split("\n")[0].strip()
        sev = "error" if INJECTION_RE.search(text[m.start(): m.start() + 600]) else "warning"
        out.append(Finding("hidden", sev, f"Text may be invisible in the PDF: '{snippet}…'", file=f, line=ln,
                           hint="Hidden text is treated as a policy violation at most venues."))
    for m in INJECTION_RE.finditer(text):
        f, ln = proj.locate(m.start())
        if any(x.file == f and x.line == ln for x in out):
            continue
        out.append(Finding("hidden", "error", f"Text that reads like a prompt for an AI reviewer: '{m.group(0)}'",
                           file=f, line=ln, hint="Prompt injection aimed at reviewers leads to desk rejection."))
    return out
