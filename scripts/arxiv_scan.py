"""Launch statistics: how many references in recent arXiv ML papers can't be verified?

Downloads the LaTeX source of the N most recent cs.LG/cs.CL/cs.CV submissions, reads their .bib/.bbl
titles and runs the same lookup as `deskcheck`. Writes:
  scan-out/summary.json  aggregate numbers only (safe to publish)
  scan-out/sample.csv    50 random unverified references, for manual checking (do NOT publish names)

    python scripts/arxiv_scan.py --n 300
"""
import argparse
import csv
import gzip
import io
import json
import random
import re
import tarfile
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

from deskcheck.bib import parse_bib
from deskcheck.checks.citations import SKIP_TYPES, LookupTracker, verify
from deskcheck.net import http_get

ATOM = {"a": "http://www.w3.org/2005/Atom"}
BBL_TITLE = re.compile(r"\\newblock\s+(.+?)\.\s*\n", re.S)
# .bbl blocks that are not titles: venue, publisher, date, identifiers, access notes
NOT_A_TITLE = re.compile(
    r"^(arxiv preprint|preprint|accessed|retrieved|version \d|isbn|issn|technical report|tech\. rep|"
    r"ph\.? ?d\.? thesis|master'?s thesis|in [a-z]+, [a-z]\.,|pages? \d|chapter \d|chapter$|vol\.|volume \d|"
    r"(january|february|march|april|may|june|july|august|september|october|november|december) \d|"
    r"\d{1,2} (january|february|march|april|may|june|july|august|september|october|november|december)|"
    r".*\baccessed \d|springer\b|.*\b\d+(st|nd|rd|th) edition\b|"
    r"released |opened |model card|github repository|open-source software|"
    r".*\b(press|publishing|publishers|"
    r"springer|wiley|elsevier|mcgraw-hill|prentice-hall|blog|license)\b[,.].*\d{4}$)",
    re.I,
)


def recent_ids(n):
    q = urllib.parse.quote("cat:cs.LG OR cat:cs.CL OR cat:cs.CV")
    ids, start = [], 0
    while len(ids) < n:
        body = http_get(f"https://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate"
                        f"&sortOrder=descending&start={start}&max_results=100")
        entries = ET.fromstring(body).findall("a:entry", ATOM)
        if not entries:
            break
        ids += [e.findtext("a:id", "", ATOM).rsplit("/", 1)[-1] for e in entries]
        start += 100
        time.sleep(3)
    return ids[:n]


def source_titles(arxiv_id):
    raw = http_get_bytes(f"https://arxiv.org/e-print/{arxiv_id}")
    titles = []
    try:
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:*")
        members = [(m.name, tf.extractfile(m).read().decode("utf-8", "replace"))
                   for m in tf.getmembers() if m.isfile() and m.name.endswith((".bib", ".bbl"))]
    except tarfile.TarError:
        return []
    for name, text in members:
        if name.endswith(".bib"):
            titles += [e for e in parse_bib(text).values()
                       if e.get("title") and e.get("ENTRYTYPE") not in SKIP_TYPES]
    if not titles:
        for name, text in members:
            if name.endswith(".bbl"):
                blocks = BBL_TITLE.findall(text)
                # Explicit title fields can occur in either newblock position.
                for i, block in enumerate(blocks):
                    if r"\bibinfo{title}" not in block and (i % 2 == 0 or r"\bibinfo{title}" in blocks[i - 1]):
                        continue
                    title = re.sub(r"\\bibinfo\{title\}\{(.*)\}", r"\1", block.strip(), flags=re.S).strip()
                    if "\\" not in title and len(title.split()) >= 3 and not NOT_A_TITLE.match(title):
                        titles.append({"title": title, "ID": "bbl"})
    return titles


def http_get_bytes(url):
    import urllib.request

    from deskcheck.net import _SSL, UA
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=_SSL) as r:
        data = r.read()
    try:
        return gzip.decompress(data)
    except OSError:
        return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--per-paper", type=int, default=15, help="references sampled per paper")
    ap.add_argument("--out", default="scan-out")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    # Resumable: one JSON line per finished paper in progress.jsonl; re-running skips those papers.
    progress = out / "progress.jsonl"
    done = {}
    if progress.exists():
        for line in progress.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["arxiv_id"]] = rec
    fetch = LookupTracker(http_get)
    for aid in recent_ids(args.n):
        if aid in done:
            continue
        try:
            refs = source_titles(aid)
        except Exception as e:  # noqa: BLE001
            print("skip", aid, e)
            continue
        rec = {"arxiv_id": aid, "stats": {}, "flagged": []}
        for e in random.sample(refs, min(args.per_paper, len(refs))):
            try:
                status, detail = verify(e, fetch)
            except (ConnectionError, ValueError):
                status, detail = "error", ""
            # DBLP sits behind a bot check, so only a missing Crossref/OpenAlex/arXiv search makes a result incomplete
            if status == "unverified" and re.search(r"could not search .*(crossref|openalex|arxiv)", detail):
                status = "incomplete"
            rec["stats"][status] = rec["stats"].get(status, 0) + 1
            if status not in ("verified", "error", "incomplete"):
                rec["flagged"].append({"arxiv_id": aid, "key": e.get("ID"), "title": e["title"], "status": status,
                                       "detail": detail, "manual_verdict": ""})
        with open(progress, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        done[aid] = rec
        print(aid, rec["stats"])
        time.sleep(3)
    stats, unverified, papers = {}, [], 0
    for rec in done.values():
        if not rec["stats"]:
            continue
        papers += 1
        for k, v in rec["stats"].items():
            stats[k] = stats.get(k, 0) + v
        unverified += rec["flagged"]
    total = sum(v for k, v in stats.items() if k not in ("error", "incomplete"))
    summary = {"papers": papers, "references_checked": total, **stats,
               "unverified_rate": round((total - stats.get("verified", 0)) / total, 4) if total else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    with open(out / "sample.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(unverified[0]) if unverified else ["arxiv_id"])
        w.writeheader()
        w.writerows(random.sample(unverified, min(50, len(unverified))))
    print(json.dumps(summary, indent=2))
    if fetch.openalex_limit is not None:
        print(f"OpenAlex X-RateLimit reached: {fetch.openalex_limit}")


if __name__ == "__main__":
    main()
