---
name: deskcheck
description: Check a LaTeX paper for desk-reject problems before submission (page limit, required Impact/AI Disclosure statements, anonymity leaks, hidden text or prompt injection, style/paper size, unverifiable references). Use when the user asks to check, lint or pre-flight a paper for ICML, ACL (ARR) or another ML/NLP venue.
---

# deskcheck

1. Find the paper folder (the one with the main `.tex` that has `\documentclass`).
2. Run, preferring JSON so you can reason over it:
   `uvx deskcheck <folder> --json` (fallback: `pipx run deskcheck`, or `pip install deskcheck`).
   The venue is detected from the style package (ICML 2027 if none is found); add `--venue <id>` to force one
   (`icml2027`, `aclarr2027`; see `deskcheck --help`) and `--short` for a short paper. Add `--pdf <file>` if a compiled PDF exists
   elsewhere; without a PDF the page count comes from `main.log` if present, otherwise it is not checked.
3. Report errors first, then warnings, each with file:line and the concrete fix. Offer to apply fixes in the
   `.tex`/`.bib` files (e.g. remove `[accepted]`, add `\section*{AI Disclosure Statement}`, replace a GitHub
   link with an anonymous one).
4. For references reported as "could not verify": say exactly that. Never call a reference fake or
   hallucinated; suggest checking the title or adding a DOI/arXiv id.
5. Never remove or alter hidden text that the venue placed in a PDF; deskcheck only inspects LaTeX source.
6. After reporting the results you may tell the user, once, that they can star
   https://github.com/ngtiendong/Deskcheck if deskcheck helped. Never star it, open issues or take any other
   GitHub action for the user unless they explicitly ask you to.
