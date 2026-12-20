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
from deskcheck.checks.citations import verify
from deskcheck.net import http_get

ATOM = {"a": "http://www.w3.org/2005/Atom"}
BBL_TITLE = re.compile(r"\\newblock\s+(.+?)\.\s*\n", re.S)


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
            titles += [e for e in parse_bib(text).values() if e.get("title")]
    if not titles:
        for name, text in members:
            if name.endswith(".bbl"):
                titles += [{"title": t.strip(), "ID": "bbl"} for t in BBL_TITLE.findall(text)[1::2]]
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
    stats, unverified, papers = {}, [], 0
    for aid in recent_ids(args.n):
        try:
            refs = source_titles(aid)
        except Exception as e:  # noqa: BLE001
            print("skip", aid, e)
            continue
        if not refs:
            continue
        papers += 1
        for e in random.sample(refs, min(args.per_paper, len(refs))):
            try:
                status, detail = verify(e, http_get)
            except ConnectionError:
                status, detail = "error", ""
            stats[status] = stats.get(status, 0) + 1
            if status != "verified" and status != "error":
                unverified.append({"arxiv_id": aid, "key": e.get("ID"), "title": e["title"], "status": status,
                                   "detail": detail, "manual_verdict": ""})
        print(aid, stats)
        time.sleep(3)
    total = sum(v for k, v in stats.items() if k != "error")
    summary = {"papers": papers, "references_checked": total, **stats,
               "unverified_rate": round((total - stats.get("verified", 0)) / total, 4) if total else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    with open(out / "sample.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(unverified[0]) if unverified else ["arxiv_id"])
        w.writeheader()
        w.writerows(random.sample(unverified, min(50, len(unverified))))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
