# deskcheck FAQ

## Why does deskcheck scan LaTeX source instead of the PDF for hidden text?

Checking the source lets authors find hidden text in their own files without exposing watermarks
that venues may add to reviewer PDFs. The check misses anything added only to the PDF.
deskcheck still reads the compiled PDF for page counts and metadata.

## Why does deskcheck say “could not verify” and never “fake”?

A lookup can miss a real publication. Databases may omit workshop papers, theses and non-English
titles. If deskcheck can't find a close match, double-check the title and identifiers in your
BibTeX entry against the original publication.

## Does deskcheck check author lists?

Only with `--check-authors` (experimental, off by default). For each reference that was verified, it compares
the BibTeX author list with the author list of the matched record in Crossref, DataCite, OpenAlex or arXiv. It
follows ACL Rolling Review's rule for a severe citation problem (https://aclrollingreview.org/references): it
warns when more than one author or more than 20% of the authors differ. A list that ends with "and others"
is compared only for the names it lists. ARR counts a list that matches another version of the paper as a mild
problem, so check which version you cite before changing anything. The check makes one more request per verified reference.

## What leaves my machine?

deskcheck runs locally. For online reference checks, the only bibliography fields it sends are
titles, DOIs and arXiv IDs. It looks up DOIs through Crossref and DataCite, searches titles
through Crossref, OpenAlex, DBLP and arXiv, and sends arXiv IDs to arXiv.

Use `--offline` to skip online lookups and send nothing. Local checks still flag missing citation
keys. By default, deskcheck caches lookup results in `~/.cache/deskcheck/refs.json`.

Two optional settings affect what deskcheck sends with requests.

- `DESKCHECK_MAILTO` sends your email address to Crossref and OpenAlex.
- `DESKCHECK_OPENALEX_KEY` (or `OPENALEX_API_KEY`) sends your API key only to OpenAlex.
  Without a key, users sharing an IP address share [OpenAlex's free daily budget](https://help.openalex.org/api/authentication/).
  If it runs out, set a [free API key](https://openalex.org/settings/api) or try again the next day.

## Why not use an LLM?

Rules make checks for missing headings and required style options reproducible and easy to trace
back to the venue's instructions. Authors still need to judge whether a disclosure covers
everything the venue asks for.

## How does deskcheck choose the venue?

deskcheck looks for a LaTeX style package that matches exactly one built-in venue. If there's
no unique match or you supply only a PDF, it defaults to `icml2027`. Override the choice with
`--venue <id>` or `--venue path/to/venue.yaml`. For ACL short papers, use
`--venue aclarr2027 --short` to apply the short-paper page limit.

## How do I add a venue?

From the repository root, run `deskcheck init-venue <venue><year>`, for example
`deskcheck init-venue neurips2027`. Replace the sample values in the generated YAML file and
link each rule to its official source under `sources`. Test the rules on a real paper and run
`pytest`. See [CONTRIBUTING.md](../CONTRIBUTING.md) for the submission steps.

## What if deskcheck is wrong?

[Open an issue](https://github.com/ngtiendong/Deskcheck/issues/new) with the `false-positive`
label. Include the exact line from the report and, if possible, a redacted LaTeX snippet or
BibTeX entry that reproduces the problem.

## Is deskcheck affiliated with ICML, ACL or OpenReview?

No. deskcheck is an independent open-source project.

## Known limitations

- Without an API key, OpenAlex allows roughly 100 searches per day per IP address, shared by everyone on the same
  network. When it runs out, deskcheck says so; set `DESKCHECK_OPENALEX_KEY` or re-run the next day.
- DBLP currently answers automated requests with a bot check, so deskcheck reports it as unreachable and relies on
  the other sources. deskcheck does not try to get around the check.
- Theses, books, technical reports and some proceedings without DOIs are often missing from every database, so they
  can show up as "could not verify".
