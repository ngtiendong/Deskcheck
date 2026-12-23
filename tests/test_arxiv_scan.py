import csv
import io
import json
import sys
import tarfile

import pytest
from conftest import ROOT

from deskcheck.net import RateLimited


@pytest.fixture
def scan(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import arxiv_scan

    return arxiv_scan


@pytest.mark.parametrize(("name", "source"), [
    ("refs.bib", "@misc{x,title={Ignore this one}}\n@article{y,title={A real paper}}"),
    ("refs.bbl", r"""\newblock \bibinfo{title}{A real paper}.
\newblock \bibinfo{title}{Too short}.
\newblock \bibinfo{title}{A \LaTeX macro here}.
"""),
])
def test_titles(scan, monkeypatch, name, source):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        member = tarfile.TarInfo(name)
        member.size = len(source)
        tar.addfile(member, io.BytesIO(source.encode()))
    monkeypatch.setattr(scan, "http_get_bytes", lambda url: archive.getvalue())
    assert [entry["title"] for entry in scan.source_titles("paper")] == ["A real paper"]


def test_scan_incomplete(scan, monkeypatch, tmp_path, capsys):
    def fetch(url):
        if "openalex" in url:
            raise RateLimited("api.openalex.org: retry in 600s, X-RateLimit-Remaining: 0")
        return None

    def verify(entry, get):
        if entry["title"] == "error":
            raise ConnectionError()
        if entry["title"] == "incomplete":
            return scan_verify(entry, get)
        return entry["title"], ""

    scan_verify = scan.verify
    refs = [{"title": s} for s in ("error", "incomplete", "verified", "unverified")]
    monkeypatch.setattr(sys, "argv", ["scan", "--out", str(tmp_path)])
    monkeypatch.setattr(scan, "recent_ids", lambda n: ["paper"])
    monkeypatch.setattr(scan, "source_titles", lambda aid: refs)
    monkeypatch.setattr(scan, "http_get", fetch)
    monkeypatch.setattr(scan, "verify", verify)
    monkeypatch.setattr(scan.time, "sleep", lambda seconds: None)
    scan.main()
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["incomplete"] == summary["error"] == summary["unverified"] == 1
    assert summary["references_checked"] == 2 and summary["unverified_rate"] == 0.5
    with (tmp_path / "sample.csv").open() as fh:
        assert [row["status"] for row in csv.DictReader(fh)] == ["unverified"]
    assert "X-RateLimit-Remaining: 0" in capsys.readouterr().out.splitlines()[-1]


@pytest.mark.parametrize("block", ["Springer, New York, NY, 2012", "arXiv preprint arXiv:2001.10773, 2020",
                                   "Ph.D. thesis, Australian National University", "Accessed 16 September 2026",
                                   "Technical Report 1999-66, Stanford InfoLab, 1999", "Pinecone blog, May 2026",
                                   "Springer Nature Switzerland, 2022", "Richard Hammack, Richmond, 3rd edition, 2018"])
def test_bbl_non_title_blocks_skipped(scan, block):
    assert scan.NOT_A_TITLE.match(block)


@pytest.mark.parametrize("title", ["In defense of the triplet loss for person re-identification",
                                   "A Survey of Press Releases in 2020", "Let's Verify Step by Step"])
def test_bbl_real_titles_kept(scan, title):
    assert not scan.NOT_A_TITLE.match(title)
