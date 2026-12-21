# Changelog

## 0.1.0 — 2026-12-21

- First release: checks for page limit, required sections, anonymity, hidden text and prompt injection in
  LaTeX, style options and paper size, reference verification via Crossref, DataCite, OpenAlex, DBLP and
  arXiv, and deadline countdown.
- Venues: ICML 2027 and ACL 2027 via ARR (`--venue aclarr2027`, `--short` for short papers).
- `--format text|json|github|sarif`; GitHub Action prints workflow annotations.
- pre-commit hook, `deskcheck init-venue <id>` to scaffold venue rules, page estimate from `main.log`/`main.aux`
  when no PDF exists.
- Agent skill (Claude Code, Codex, Cursor).
