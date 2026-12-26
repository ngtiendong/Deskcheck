"""Reference checks: undefined keys, and every cited reference looked up in
Crossref, DataCite, OpenAlex, DBLP and arXiv. A miss is reported as "could not verify",
never as fake: databases miss workshop papers, theses and non-English titles."""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional, Tuple

from ..bib import load_bibs
from ..context import Context
from ..findings import Finding
from ..net import Cache, RateLimited, http_get
from . import authors as author_check

MATCH = 0.90
ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?")
SKIP_TYPES = {"misc", "online", "software", "dataset", "manual", "electronic", "webpage"}
# Often missing from Crossref/OpenAlex/DBLP/arXiv, so a miss is only a hint, not a warning.
UNINDEXED_TYPES = {"book", "inbook", "booklet", "phdthesis", "mastersthesis", "techreport", "unpublished"}
MATH_RE = re.compile(r"<mml:math\b.*?</mml:math>|\$[^$]*\$", re.S)
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
TRAILING_DATE_RE = re.compile(rf",\s*\(?(?:(?:{MONTHS})[a-z]*\.?\s+)?(?:19|20)\d{{2}}\)?\s*$", re.I)


def norm(title: str) -> str:
    t = re.sub("[\u2010-\u2015]", " ", title)  # dashes separate words
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = MATH_RE.sub(" ", t)
    t = re.sub(r"<[^>]+>", " ", t)  # JATS/HTML tags in registry titles
    t = re.sub(r"(\w)['`](\w)", r"\1\2", t)  # Let's -> Lets, as arXiv indexes it
    # BibTeX markup: {N}ewton -> Newton, \emph{X} -> X, \"{o} -> o
    t = re.sub(r"\\[a-zA-Z]+\*?\s*|\\[^a-zA-Z\s]", "", t).replace("{", "").replace("}", "")
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def search_title(title: str) -> str:
    """The title as sent to the search APIs: no trailing ', 2020' or ', April 2025' copied from the year."""
    t = TRAILING_DATE_RE.sub("", title).strip()
    return t if len(t.split()) >= 3 else title


def similar(a: str, b: str) -> float:
    """a: a title found in a database, b: the cited title."""
    raw_b = b
    a, b = norm(search_title(a)), norm(search_title(b))
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    short, long_ = sorted((a, b), key=len)
    # titles with a subtitle are often stored without it; a prefix such as "Letter to the Editor" or
    # "Position:" (ICML position papers) is often added or dropped
    if len(short) > 25 and long_.startswith(short):
        return 0.95
    if len(short.split()) >= 6 and long_.endswith(" " + short):
        return 0.95
    # only a prefix on the cited title (b): "Position: X" cites X, but a record "Foo: X" is not X
    if ":" in raw_b and len(a) >= 20 and norm(raw_b.split(":", 1)[1]) == a:
        return 0.95
    return difflib.SequenceMatcher(None, a, b).ratio()


def _json(fetch, url):
    body = fetch(url)
    if not body:
        return None
    try:
        return json.loads(body)
    except ValueError:
        # e.g. an HTML "busy" page served with a 2xx status
        raise ValueError(f"{url.split('/')[2]} returned a non-JSON response") from None


def _search(fn, fetch, title: str, down: List[str], name: str) -> List[str]:
    """Run one title search; a source that is down or answers garbage is noted and skipped."""
    try:
        return fn(fetch, title)
    except (ConnectionError, ValueError):
        down.append(name)
        return []


def crossref_doi(fetch, doi: str) -> Optional[str]:
    data = _json(fetch, "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))
    if not data:
        return None
    titles = data.get("message", {}).get("title") or []
    return titles[0] if titles else ""


def datacite_doi(fetch, doi: str) -> Optional[str]:
    """arXiv (10.48550), Zenodo and many dataset DOIs are registered with DataCite, not Crossref."""
    data = _json(fetch, "https://api.datacite.org/dois/" + urllib.parse.quote(doi, safe="/"))
    if not data:
        return None
    titles = (data.get("data") or {}).get("attributes", {}).get("titles") or []
    return titles[0].get("title", "") if titles else ""


def crossref(fetch, title: str) -> List[str]:
    q = urllib.parse.quote(norm(search_title(title)), safe="")
    data = _json(fetch, f"https://api.crossref.org/works?query.bibliographic={q}&rows=5&select=title")
    items = (data or {}).get("message", {}).get("items", [])
    return [item["title"][0] for item in items if item.get("title")]


def openalex(fetch, title: str) -> List[str]:
    q = urllib.parse.quote(norm(search_title(title)))
    data = _json(fetch, f"https://api.openalex.org/works?search={q}&per-page=5&select=title,doi")
    return [r.get("title") or "" for r in (data or {}).get("results", [])]


def dblp(fetch, title: str) -> List[str]:
    q = urllib.parse.quote(norm(search_title(title)))
    data = _json(fetch, f"https://dblp.org/search/publ/api?q={q}&format=json&h=5")
    hits = (((data or {}).get("result") or {}).get("hits") or {}).get("hit") or []
    return [re.sub(r"\.$", "", h.get("info", {}).get("title", "")) for h in hits]


def arxiv(fetch, title: str = "", arxiv_id: str = "") -> List[str]:
    if arxiv_id:
        url = f"https://export.arxiv.org/api/query?id_list={arxiv_id}"
    else:
        q = urllib.parse.quote(f'ti:"{norm(search_title(title))}"')
        url = f"https://export.arxiv.org/api/query?search_query={q}&max_results=5"
    body = fetch(url)
    if not body:
        return []
    ns = {"a": "http://www.w3.org/2005/Atom"}
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    return [re.sub(r"\s+", " ", e.findtext("a:title", "", ns)).strip() for e in root.findall("a:entry", ns)]


class LookupTracker:
    """Remember OpenAlex limits even if a subsequent search succeeds."""

    def __init__(self, fetch):
        self.fetch = fetch
        self.openalex_limit = None

    def __call__(self, url):
        try:
            return self.fetch(url)
        except RateLimited as exc:
            if urllib.parse.urlsplit(url).hostname == "api.openalex.org":
                self.openalex_limit = str(exc)
            raise


def _concept_match(a, b):
    short, long = sorted((norm(a), norm(b)), key=len)
    return bool(short) and f" {short} " in f" {long} "


def _short_title(found: str, title: str) -> bool:
    """A registry may store only the part before the colon: DOI 10.3115/1073083.1073135 is titled 'BLEU'."""
    head = norm(title.split(":", 1)[0])
    return ":" in title and len(head) >= 4 and norm(found) == head


def _arxiv_id(entry: dict) -> str:
    blob = " ".join(entry.get(k, "") for k in ("eprint", "journal", "url", "note", "archiveprefix", "howpublished"))
    m = ARXIV_ID_RE.search(blob) if "arxiv" in blob.lower() or entry.get("eprint") else None
    return m.group(1) if m else ""


def _has_id(entry: dict) -> bool:
    """A @misc-style entry with a DOI or an arXiv id is a paper that can be looked up."""
    return bool(entry.get("doi", "").strip() or _arxiv_id(entry))


def verify(entry: dict, fetch: Callable[[str], Optional[str]]) -> Tuple[str, str]:
    """Return (status, detail). status: verified | doi_mismatch | doi_not_found | unverified."""
    title = entry.get("title", "")
    sources = (("crossref", crossref), ("openalex", openalex), ("dblp", dblp))
    doi = entry.get("doi", "").replace(r"\_", "_").replace(r"\&", "&").replace("{", "").replace("}", "").strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
    if doi:
        found = crossref_doi(fetch, doi)
        registry = "Crossref"
        if found is None:
            try:
                found = datacite_doi(fetch, doi)
                registry = "DataCite"
            except (ConnectionError, ValueError):
                found = None
        if found is None:
            status = ("doi_not_found", f"DOI {doi} is not registered in Crossref or DataCite")
        elif (similar(found, title) >= MATCH or (registry == "DataCite" and _concept_match(found, title))
              or _short_title(found, title)):
            return "verified", f"{registry.lower()}:{doi}"
        else:
            status = ("doi_mismatch", f"DOI {doi} belongs to '{found}'")
        # the DOI is wrong, but the paper itself may still exist
        for name, fn in sources:
            if any(similar(t, title) >= MATCH for t in _search(fn, fetch, title, [], name)):
                return status[0], status[1] + f" (the title itself was found in {name})"
        return status
    aid = _arxiv_id(entry)
    if aid and any(similar(t, title) >= MATCH for t in arxiv(fetch, arxiv_id=aid)):
        return "verified", f"arxiv:{aid}"
    down: List[str] = []
    sources += (("arxiv", arxiv),)
    for name, fn in sources:
        if any(similar(t, title) >= MATCH for t in _search(fn, fetch, title, down, name)):
            return "verified", name
    if len(down) == len(sources):
        raise ConnectionError(f"{', '.join(down)} are all unreachable")
    if down:
        return "unverified", f"not found; could not search {', '.join(down)} (unreachable)"
    return "unverified", "not found in Crossref, OpenAlex, DBLP or arXiv"


def _author_findings(e: dict, detail: str, fetch) -> List[Finding]:
    try:
        source, record = author_check.record_authors(fetch, detail, norm(search_title(e["title"])), similar, MATCH)
    except (ConnectionError, ValueError):
        return []
    result = author_check.compare(e["author"], [r for r in record if r])
    if not result or not author_check.is_severe(result[0], result[1]):
        return []
    wrong, total, missing, extra = result
    parts = []
    if missing:
        parts.append("not in the record: " + ", ".join(missing[:4]) + (" …" if len(missing) > 4 else ""))
    if extra:
        parts.append("missing from the .bib: " + ", ".join(extra[:4]) + (" …" if len(extra) > 4 else ""))
    return [Finding("citations", "warning",
                    f"[{e['ID']}] check the author list: it differs from {source} ({wrong} of {total} authors): "
                    + "; ".join(parts),
                    file=e.get("_file"),
                    hint="ARR treats more than 1 author or more than 20% of the authors listed incorrectly as "
                    f"severe, but a list that matches another version of the paper as mild: "
                    f"{author_check.ARR_REFERENCES}. Check which version you cite.")]


def _ids(ids, limit=10):
    shown = ", ".join(f"[{i}]" for i in sorted(ids)[:limit])
    return shown + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def run(ctx: Context) -> List[Finding]:
    proj = ctx.project
    if proj is None:
        return []
    out: List[Finding] = []
    keys = proj.cited_keys()
    bibs = proj.bib_files()
    entries = load_bibs(bibs)
    if keys and not bibs and "thebibliography" not in proj.text:
        if proj.main.with_suffix(".bbl").is_file():
            # arXiv sources and some shared projects keep only the compiled .bbl: the PDF is fine.
            return [Finding("citations", "info", "References were not checked: only a .bbl file was found, "
                            "no .bib file.", file=proj.main.name,
                            hint="Run deskcheck on the folder that has the .bib file to check the references.")]
        return [Finding("citations", "warning", "Citations found but no .bib file.", file=proj.main.name)]
    if bibs:
        for k in keys:
            if k not in entries:
                out.append(Finding("citations", "error", f"\\cite{{{k}}} has no entry in the .bib file(s).",
                                   file=proj.main.name, hint="Shows up as [?] in the PDF."))
    cited = [entries[k] for k in keys if k in entries]
    ctx.extras["references_cited"] = len(cited)
    if not ctx.network:
        return out
    fetch = LookupTracker(ctx.fetch or http_get)
    cache = Cache() if ctx.fetch is None else None
    todo, no_title, not_indexed = [], [], []
    for e in cited:
        if not e.get("title"):
            no_title.append(e["ID"])
        elif e.get("ENTRYTYPE") in SKIP_TYPES and not _has_id(e):
            not_indexed.append(e["ID"])
        else:
            todo.append(e)

    def work(e):
        ck = "v1|" + (e.get("doi") or "") + "|" + norm(e.get("title", ""))
        if cache is not None and (hit := cache.get(ck)) and hit[0] == "verified":
            return e, tuple(hit)
        try:
            res = verify(e, fetch)
        except (ConnectionError, ValueError) as exc:
            res = ("error", str(exc))
        if cache is not None and res[0] != "error":
            cache.set(ck, list(res))
        return e, res

    stats = {"verified": 0, "unverified": 0, "doi_mismatch": 0, "doi_not_found": 0, "error": 0}
    failed = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for e, (status, detail) in pool.map(work, todo):
            stats[status] = stats.get(status, 0) + 1
            if status == "error":
                failed.append(e["ID"])
            where = e.get("_file")
            if status == "verified" and ctx.check_authors and e.get("author"):
                out += _author_findings(e, detail, fetch)
            if status == "unverified" and e.get("ENTRYTYPE") in UNINDEXED_TYPES:
                out.append(Finding("citations", "info", f"Could not verify [{e['ID']}] '{e['title']}' "
                                   f"(@{e['ENTRYTYPE']}: often not indexed)", file=where,
                                   hint="Books, theses and technical reports are often missing from the "
                                   "databases; check this one by hand."))
            elif status == "unverified":
                out.append(Finding("citations", "warning", f"Could not verify [{e['ID']}] '{e['title']}'",
                                   file=where, hint="Check the title, or add a DOI/arXiv id. "
                                   "Workshop papers and theses are often missing from databases."))
            elif status in ("doi_mismatch", "doi_not_found"):
                out.append(Finding("citations", "warning", f"[{e['ID']}] {detail}", file=where))
    if fetch.openalex_limit is not None:
        out.append(Finding(
            "citations", "info",
            "OpenAlex's free daily lookup budget for your network is used up, "
            "so some references were only checked in Crossref and arXiv.",
            hint="Set DESKCHECK_OPENALEX_KEY (free key: https://openalex.org/settings/api) or re-run tomorrow.",
        ))
    # Every cited reference is accounted for: a reference that was not looked up is said so, with the reason.
    if stats["error"]:
        out.append(Finding("citations", "info", f"{stats['error']} reference(s) not checked (network error): "
                           + _ids(failed), hint="Re-run later, or use --offline."))
    if not_indexed:
        out.append(Finding("citations", "info", f"{len(not_indexed)} reference(s) not checked (web page, dataset, "
                           "software or other @misc entry): " + _ids(not_indexed),
                           hint="These are not indexed in Crossref, OpenAlex or arXiv; check each link by hand. "
                           "If one is a paper, add its DOI or arXiv id and it will be looked up."))
    if no_title:
        out.append(Finding("citations", "info", f"{len(no_title)} reference(s) not checked (no title in the .bib "
                           "entry): " + _ids(no_title), hint="Add a title so the reference can be looked up."))
    stats["not_checked"] = len(not_indexed) + len(no_title)
    if cache is not None:
        cache.save()
    ctx.extras["citation_stats"] = stats
    return out
