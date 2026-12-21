import json

from deskcheck import cli
from deskcheck.checks import citations
from deskcheck.checks.citations import similar, verify
from deskcheck.context import Context
from deskcheck.latex import load_project
from deskcheck.rules import available_venues, load_rules


def test_similarity_handles_case_and_subtitles():
    assert similar("Attention is all you need", "Attention Is All You Need.") == 1.0
    assert similar("Deep Residual Learning for Image Recognition",
                   "Deep Residual Learning for Image Recognition: a study") >= 0.9
    assert similar("Attention is all you need", "Quantum gradient folding") < 0.5


def test_verify_doi_mismatch(fake_web):
    web = fake_web(dois={"10.1145/3065386": "ImageNet classification with deep convolutional neural networks"})
    status, detail = verify({"title": "Quantum Gradient Folding", "doi": "10.1145/3065386"}, web)
    assert status == "doi_mismatch" and "ImageNet" in detail


def test_verify_found_by_title(fake_web):
    web = fake_web(titles=["Attention Is All You Need"])
    assert verify({"title": "Attention is all you need"}, web)[0] == "verified"


def test_citations_check_on_example(example_dir, fake_web):
    web = fake_web(titles=["Attention Is All You Need"],
                   dois={"10.1145/3065386": "ImageNet classification with deep convolutional neural networks"})
    ctx = Context(rules=load_rules("icml2027"), project=load_project(example_dir), network=True, fetch=web)
    f = citations.run(ctx)
    text = " | ".join(x.message for x in f)
    assert "missingkey2024" in text                       # undefined key -> error
    assert "smith2026quantum" in text and "ImageNet" in text
    assert "vaswani" not in text
    assert ctx.extras["citation_stats"]["verified"] == 1
    assert not any("fake" in x.message.lower() for x in f)


def test_cli_json_offline(example_dir, capsys):
    code = cli.main([str(example_dir), "--offline", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and not out["ok"]
    checks = {f["check"] for f in out["findings"]}
    assert {"style", "sections", "anonymity", "hidden", "citations"} <= checks
    assert out["deadlines"][0]["name"]


def test_cli_good_paper_passes(good_dir, capsys):
    assert cli.main([str(good_dir), "--offline"]) == 0
    assert "0 error(s)" in capsys.readouterr().out


def test_venues_listed():
    assert "icml2027" in available_venues()


def test_source_returning_html_is_skipped_not_fatal():
    """DBLP sometimes answers a JSON query with an HTML page; the other sources must still be used."""
    def fetch(url):
        if "dblp.org" in url:
            return "<html>busy</html>"
        if "openalex.org" in url:
            return json.dumps({"results": []})
        if "arxiv.org" in url:
            return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                    "<title>Attention Is All You Need</title></entry></feed>")
        return None

    assert verify({"title": "Attention Is All You Need"}, fetch) == ("verified", "arxiv")
    status, detail = verify({"title": "Nothing Like This Exists Anywhere At All"}, fetch)
    assert status == "unverified" and "dblp" in detail


def test_all_sources_down_is_an_error_not_unverified():
    def fetch(url):
        raise ConnectionError("offline")

    try:
        verify({"title": "Attention Is All You Need"}, fetch)
    except ConnectionError:
        pass
    else:
        raise AssertionError("expected ConnectionError")


def test_arxiv_doi_is_checked_in_datacite():
    def fetch(url):
        if "api.datacite.org/dois/10.48550/arXiv.1706.03762" in url:
            return json.dumps({"data": {"attributes": {"titles": [{"title": "Attention Is All You Need"}]}}})
        return None  # Crossref and everything else: 404

    assert verify({"title": "Attention Is All You Need", "doi": "10.48550/arXiv.1706.03762"}, fetch) == (
        "verified", "datacite:10.48550/arXiv.1706.03762")
    status, detail = verify({"title": "Attention Is All You Need", "doi": "10.48550/arXiv.0000.00000"}, fetch)
    assert status == "doi_not_found" and "Crossref or DataCite" in detail
