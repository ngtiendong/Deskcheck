# Changelog

## Unreleased

- A cited paper folder with a compiled `.bbl` but no `.bib` (as in arXiv sources) now gets an info line,
  "References were not checked: only a .bbl file was found", instead of the warning "Citations found but no
  .bib file". With neither file the warning stays.
- The hint for a link to a public repository now says that a link to someone else's public tool or dataset is
  fine; only your own code or data must be anonymised. The finding itself is unchanged.
- ACL 2027 (ARR) rules re-checked against the official pages on 2026-12-26: no change needed.

## 0.1.5 — 2026-12-25

- @misc, @online, @software and @dataset entries that carry a DOI or an arXiv id (the usual way arXiv papers are cited)
  are now looked up like any other paper. On the 238-paper sample, 25 of 27 such entries were verified; the other
  2 hit an arXiv timeout and were reported as "not checked (network error)".
- ACL/ARR review mode: the page check no longer says "Could not find where the main body ends" when the margin
  line number is extracted on the same line as the heading ("Limitations 573").
- References that are not looked up are now listed as "not checked" with the reason (web page, dataset or
  software entry; no title; network error) instead of being left out. The References line shows "not checked N".
- An address written as `\href{mailto:x}{x}` is reported once, not twice (4 of 40 recent arXiv papers had
  this), and `name\_x@...` is shown as `name_x@...` instead of being cut at the `\_`.
- After a run with no errors, a person at a terminal sees one line inviting a GitHub star and false-positive
  reports. Never shown in CI, in piped output or in json/github/sarif; hide it with `--no-tip` or
  `DESKCHECK_NO_TIP=1`.

## 0.1.4 — 2026-12-24

- GitHub Action renamed to "Desk-reject check for LaTeX papers" so it can be listed on GitHub Marketplace
  (the name "deskcheck" is taken by an existing GitHub organization). Usage is unchanged:
  `uses: ngtiendong/Deskcheck@v0.1.4`.
- Claude Code plugin: `claude plugin marketplace add ngtiendong/Deskcheck`, then
  `claude plugin install deskcheck@deskcheck`.
- Example GitHub workflow for paper repositories in `examples/github-workflow/`; README quick start works by
  copy and paste.

## 0.1.3 — 2026-12-24

- `--check-authors` (experimental, off by default): warns when a verified reference's author list differs from
  the matched record by more than one author or by more than 20% of the authors, ARR's rule for a severe
  citation problem. The warning asks you to check which version of the paper you cite.
- PyPI description and keywords now name ICML 2027, ACL Rolling Review and reference checking.
- ACL (A4 venues): a warning when `\documentclass` asks for `letterpaper`.

## 0.1.2 — 2026-12-23

- ICML 2027: the AI Disclosure Statement may come before or after the references (the generative-AI policy allows
  both), so its placement is no longer warned about.
- Fewer false "could not verify" warnings, found in a scan of 3,232 references from 238 recent arXiv papers:
  - titles written as `\href{url}{Title}` are read correctly, and an arXiv link there is used for the lookup;
  - apostrophes are matched the way arXiv indexes them ("Let's" as "Lets");
  - MathML in registry titles and `$...$` math in BibTeX titles no longer cause a DOI mismatch;
  - a prefix on the cited title ("Position:", a tool name before the colon) or a long title stored with a prefix
    ("Letter to the Editor—…") still matches; a database record with an extra prefix does not verify a short title;
  - a trailing ", 2020" or ", April 2025" in a title is not searched.
- Books, theses and technical reports that can't be found are reported as info, not warnings: they are often not
  indexed.

## 0.1.1 — 2026-12-22

Fewer false "could not verify" warnings, found by checking 422 references from 32 recent arXiv papers:
- Crossref title search runs first; OpenAlex's free per-IP daily budget is no longer used up quickly. Per-host
  throttling, `Retry-After`, and one clear message (with `DESKCHECK_OPENALEX_KEY`) when a source is rate-limited.
- arXiv/Zenodo DOIs are checked in DataCite; LaTeX escapes in DOIs (`\_`) are removed; a DOI registered under the
  short title (e.g. "BLEU") counts as a match.
- BibTeX markup in titles (`{N}ewton`, `\emph{}`) no longer breaks matching.
- The venue is detected from the style package when `--venue` is not given.
- docs/FAQ.md with known limitations (OpenAlex quota, DBLP bot check, unindexed theses and books).

## 0.1.0 — 2026-12-21

- First release: checks for page limit, required sections, anonymity, hidden text and prompt injection in
  LaTeX, style options and paper size, reference verification via Crossref, DataCite, OpenAlex, DBLP and
  arXiv, and deadline countdown.
- Venues: ICML 2027 and ACL 2027 via ARR (`--venue aclarr2027`, `--short` for short papers).
- `--format text|json|github|sarif`; GitHub Action prints workflow annotations.
- pre-commit hook, `deskcheck init-venue <id>` to scaffold venue rules, page estimate from `main.log`/`main.aux`
  when no PDF exists.
- Agent skill (Claude Code, Codex, Cursor).
