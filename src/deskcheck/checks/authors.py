"""Optional author-list check (--check-authors, experimental).

ACL Rolling Review treats "more than 1 author or more than 20% of the authors listed incorrectly" as a severe
citation problem (https://aclrollingreview.org/references). We follow that rule: either condition is enough.
ARR counts author lists that match another version of the paper as mild, so a finding asks the author to check
the version they cite rather than calling the list wrong."""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Callable, List, Optional, Tuple

ARR_REFERENCES = "https://aclrollingreview.org/references"
PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "le", "la", "du", "dos", "das", "ter", "ten"}
MAX_RECORD_AUTHORS = 50


LATEX_LETTERS = {r"\AA": "A", r"\aa": "a", r"\O": "O", r"\o": "o", r"\AE": "AE", r"\ae": "ae", r"\OE": "OE",
                 r"\oe": "oe", r"\ss": "ss", r"\L": "L", r"\l": "l", r"\i": "i", r"\j": "j"}
# two-letter commands also when glued to the next letters, as in "\AAstr\"om" from some exports
LATEX_LETTER_RE = re.compile(r"\\(AA|aa|AE|ae|OE|oe|ss|(?:O|o|L|l|i|j)(?![a-zA-Z]))\s*")


def _ascii(s: str) -> str:
    s = LATEX_LETTER_RE.sub(lambda m: LATEX_LETTERS["\\" + m.group(1)], s)
    s = re.sub(r"\\[a-zA-Z]+\s*|\\[^a-zA-Z\s]", "", s)  # \"{o} -> {o}, \'e -> e
    s = s.replace("{", "").replace("}", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip()


def _split_bib_authors(field: str) -> Tuple[List[str], bool]:
    """Split a BibTeX author field on ' and ' at brace depth 0. Returns (names, truncated)."""
    parts, depth, buf, i = [], 0, "", 0
    while i < len(field):
        c = field[i]
        depth += c == "{"
        depth -= c == "}"
        if depth == 0 and re.match(r"\s+and\s+", field[i:], re.I):
            parts.append(buf)
            buf = ""
            i += re.match(r"\s+and\s+", field[i:], re.I).end()
            continue
        buf += c
        i += 1
    parts.append(buf)
    names = [p.strip() for p in parts if p.strip()]
    truncated = bool(names) and names[-1].lower() in ("others", "et al", "et al.")
    if truncated:
        names = names[:-1]
    return names, truncated


def name_key(name: str) -> Tuple[str, str]:
    """(family, first initial), lower-case ASCII. Corporate names in braces become one family name."""
    raw = name.strip()
    if raw.startswith("{") and raw.endswith("}") and raw.count("{") == 1:
        return re.sub(r"[^a-z0-9]", "", _ascii(raw).lower()), ""
    s = _ascii(raw)
    if "," in s:
        family, given = s.split(",", 1)
    else:
        words = s.split()
        if not words:
            return "", ""
        # family name starts at the first lower-case particle (von Neumann), else it is the last word
        idx = next((i for i, w in enumerate(words[:-1]) if w.lower() in PARTICLES and i > 0), len(words) - 1)
        family, given = " ".join(words[idx:]), " ".join(words[:idx])
    family = re.sub(r"[^a-z]", "", family.lower())
    given = re.sub(r"[^a-z ]", " ", given.lower()).split()
    return family, (given[0][0] if given else "")


def _match(bib: Tuple[str, str], record: List[Tuple[str, str]], full: List[str], used: set) -> Optional[int]:
    fam, ini = bib
    if not fam:
        return None
    hits = [i for i, (f, _) in enumerate(record) if f == fam and i not in used]
    if len(hits) > 1 and ini:
        hits = [i for i in hits if record[i][1] in ("", ini)] or hits
    if hits:
        return hits[0]
    # display names such as "Pedro Domingos" or a family name written differently ("Zhang-Li")
    for i, name in enumerate(full):
        if i not in used and len(fam) >= 4 and fam in re.sub(r"[^a-z]", "", name):
            return i
    return None


def compare(bib_field: str, record: List[str]) -> Optional[Tuple[int, int, List[str], List[str]]]:
    """Return (wrong, total, bib names not in record, record names not in bib) or None if not comparable."""
    names, truncated = _split_bib_authors(bib_field)
    if len(names) < 2 or not record or len(record) > MAX_RECORD_AUTHORS:
        return None
    rec_keys = [name_key(n) for n in record]
    full = [_ascii(n).lower() for n in record]
    used, missing = set(), []
    for n in names:
        i = _match(name_key(n), rec_keys, full, used)
        if i is None:
            missing.append(n)
        else:
            used.add(i)
    if not used:
        return None  # no author in common: almost always a different paper with a similar title, not a wrong list
    extra = [] if truncated else [record[i] for i in range(len(record)) if i not in used]
    # a replaced author shows up once on each side but is one author listed incorrectly
    wrong = max(len(missing), len(extra))
    return wrong, max(len(names), len(record)), missing, extra


def is_severe(wrong: int, total: int) -> bool:
    """ARR: more than 1 author OR more than 20% of the authors listed incorrectly."""
    return wrong > 1 or wrong / total > 0.20


def _json(fetch, url):
    body = fetch(url)
    if not body:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


def _best(items, get_title, title, similar, match):
    scored = [(similar(get_title(i), title), n, i) for n, i in enumerate(items)]
    scored = [x for x in scored if x[0] >= match]
    return max(scored, key=lambda x: (x[0], -x[1]))[2] if scored else None


def record_authors(fetch: Callable[[str], Optional[str]], detail: str, title: str,
                   similar: Callable[[str, str], float], match: float) -> Tuple[str, List[str]]:
    """Author list of the record that verify() matched, from the source named in its detail."""
    source, _, ident = detail.partition(":")
    if source == "crossref" and ident:
        data = _json(fetch, "https://api.crossref.org/works/" + urllib.parse.quote(ident, safe="/"))
        authors = ((data or {}).get("message") or {}).get("author") or []
        return "Crossref", [" ".join(x for x in (a.get("given"), a.get("family") or a.get("name")) if x)
                            for a in authors]
    if source == "datacite" and ident:
        data = _json(fetch, "https://api.datacite.org/dois/" + urllib.parse.quote(ident, safe="/"))
        creators = (((data or {}).get("data") or {}).get("attributes") or {}).get("creators") or []
        return "DataCite", [c.get("name", "") for c in creators]
    q = urllib.parse.quote(title)
    if source == "crossref":
        data = _json(fetch, f"https://api.crossref.org/works?query.bibliographic={q}&rows=5&select=title,author")
        items = [i for i in ((data or {}).get("message") or {}).get("items", []) if i.get("title")]
        best = _best(items, lambda i: i["title"][0], title, similar, match)
        if best:
            return "Crossref", [" ".join(x for x in (a.get("given"), a.get("family") or a.get("name")) if x)
                                for a in best.get("author", [])]
    if source == "openalex":
        data = _json(fetch, f"https://api.openalex.org/works?search={q}&per-page=5&select=title,authorships")
        best = _best((data or {}).get("results", []), lambda r: r.get("title") or "", title, similar, match)
        if best:
            return "OpenAlex", [(a.get("author") or {}).get("display_name", "") for a in best.get("authorships", [])]
    if source == "arxiv":
        url = (f"https://export.arxiv.org/api/query?id_list={ident}" if ident else
               "https://export.arxiv.org/api/query?search_query=" + urllib.parse.quote(f'ti:"{title}"')
               + "&max_results=5")
        body = fetch(url)
        if body:
            ns = {"a": "http://www.w3.org/2005/Atom"}
            try:
                root = ET.fromstring(body)
            except ET.ParseError:
                return "arXiv", []
            for e in root.findall("a:entry", ns):
                t = re.sub(r"\s+", " ", e.findtext("a:title", "", ns)).strip()
                if ident or similar(t, title) >= match:
                    return "arXiv", [a.findtext("a:name", "", ns) for a in e.findall("a:author", ns)]
    return "", []
