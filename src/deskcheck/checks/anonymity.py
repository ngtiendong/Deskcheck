from __future__ import annotations

import re
from typing import List
from urllib.parse import urlparse

from ..context import Context
from ..findings import Finding
from ..pdf import PdfInfo

URL_RE = re.compile(r"\\(?:url|href)\s*\{([^}]+)\}|(https?://[^\s}\\]+)")
EMAIL_RE = re.compile(r"(?:[A-Za-z0-9._%+-]|\\_)+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")  # LaTeX writes _ as \_
GRANT_RE = re.compile(r"\b(grant|award)\s*(no\.?|number|#)?\s*[A-Z]{0,6}[-\s]?\d{4,}", re.I)
ACK_RE = re.compile(r"\\(?:section|subsection|paragraph)\*?\s*\{\s*acknowledge?ments?\s*\}|\\begin\{ack\}", re.I)
SELF_RE = re.compile(r"\b(?:in )?our (?:previous|prior|earlier) (?:work|paper|study)\b", re.I)
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly"}
CODE_HOSTS = {"github.com", "gitlab.com", "bitbucket.org", "huggingface.co"}


def run(ctx: Context) -> List[Finding]:
    out: List[Finding] = []
    anon = ctx.rules.get("anonymity", {})
    allowed = set(anon.get("allowed_link_hosts", []))
    proj = ctx.project
    if proj is not None:
        text = proj.text
        body_end = re.search(r"\\bibliography\s*\{|\\printbibliography", text)
        for m in URL_RE.finditer(text):
            url = (m.group(1) or m.group(2)).strip()
            host = urlparse(url if "://" in url else "https://" + url).netloc.lower().removeprefix("www.")
            if not host or host in allowed:
                continue
            f, ln = proj.locate(m.start())
            if host in SHORTENERS:
                out.append(Finding("anonymity", "warning", f"Shortened URL ({url}) can hide a non-anonymous link.",
                                   file=f, line=ln))
            elif host in CODE_HOSTS:
                out.append(Finding("anonymity", "error", f"Link to a public code repository: {url}",
                                   file=f, line=ln, hint="If it is your own code or data, use an anonymous repository "
                                   "(anonymous.4open.science) or the supplementary zip. A link to someone else's "
                                   "public tool or dataset that you only use is fine."))
        seen = set()
        for m in EMAIL_RE.finditer(text):
            if body_end and m.start() > body_end.start():
                continue
            email = m.group(0).replace("\\_", "_")
            if email.lower().endswith(("example.com", "domain.com")):
                continue
            f, ln = proj.locate(m.start())
            if (email.lower(), f, ln) in seen:  # \href{mailto:x}{x} is one address, not two
                continue
            seen.add((email.lower(), f, ln))
            out.append(Finding("anonymity", "warning", f"Email address in the paper: {email}", file=f, line=ln))
        if anon.get("forbid_acknowledgements"):
            m = ACK_RE.search(text)
            if m:
                f, ln = proj.locate(m.start())
                out.append(Finding("anonymity", "error", "Acknowledgements section in a submission.",
                                   file=f, line=ln, hint="Remove it for review; add it back at camera-ready."))
        for m in GRANT_RE.finditer(text):
            f, ln = proj.locate(m.start())
            out.append(Finding("anonymity", "warning", f"Possible grant number: '{m.group(0)}'", file=f, line=ln))
        for m in SELF_RE.finditer(text):
            f, ln = proj.locate(m.start())
            out.append(Finding("anonymity", "warning", f"'{m.group(0)}' may reveal authorship.", file=f, line=ln,
                               hint="Refer to your prior work in the third person."))
    if ctx.pdf is not None:
        md = PdfInfo(ctx.pdf).metadata()
        author = md.get("Author", "").strip()
        if author and author.lower() not in ("anonymous", "anonymous authors", "unknown"):
            out.append(Finding("anonymity", "error", f"PDF metadata Author field is '{author}'.", file=ctx.pdf.name,
                               hint="Set \\hypersetup{pdfauthor={}} or strip metadata before uploading."))
        for key in ("Creator", "Producer", "Title", "Subject", "Keywords"):
            val = md.get(key, "")
            if EMAIL_RE.search(val) or re.search(r"/(Users|home)/[^/\s]+", val):
                out.append(Finding("anonymity", "warning", f"PDF metadata {key} may identify you: '{val[:80]}'",
                                   file=ctx.pdf.name))
    return out
