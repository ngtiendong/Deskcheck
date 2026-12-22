# Contributing

## Add a venue (the most useful PR)

1. Run `deskcheck init-venue <venue><year>` from the repository root (for example, `deskcheck init-venue neurips2027`).
2. Fill in page limit, required sections, style package, paper size and deadlines. **Every value needs a link
   to the official page it comes from** under `sources:`.
3. Run `deskcheck your-paper/ --venue <venue><year>` on a real paper, and `pytest`.
4. Open a PR with the label `venue`.

## Report a false positive

Open an issue with the label `false-positive`: paste the deskcheck line and, if possible, the BibTeX entry or
the LaTeX snippet. We aim to fix false positives within a day during deadline weeks.

## Development

```bash
pip install -e ".[dev]"
pytest -q          # offline, ~1s
ruff check src tests scripts
python scripts/live_smoke.py   # hits the real APIs
```

Run `python scripts/build_site.py` and open `site/index.html` to preview the documentation locally.

Wording rule: a reference that can't be found is "could not verify", never "fake" or "hallucinated".
