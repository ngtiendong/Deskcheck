import json
import urllib.parse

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


def test_crossref_title_first():
    def fetch(url):
        assert url == "https://api.crossref.org/works?query.bibliographic=one%20two&rows=5&select=title"
        return json.dumps({"message": {"items": [{}, {"title": ["One & Two"]}]}})

    assert verify({"title": "One & Two"}, fetch) == ("verified", "crossref")


def test_latex_doi(fake_web):
    web = fake_web(dois={"10.1162/dint_a_00282": "A paper"})
    assert verify({"title": "A paper", "doi": r" {10.1162/dint\_a\_00282} "}, web)[0] == "verified"


def test_concept_doi():
    def fetch(url):
        if "api.datacite.org" in url:
            titles = [{"title": "rdkit/rdkit: 2026_09_3 (Q3 2026) Release"}]
            return json.dumps({"data": {"attributes": {"titles": titles}}})
        return None

    assert verify({"title": "RDKit", "doi": "10.5281/zenodo.1"}, fetch)[0] == "verified"
    assert verify({"title": "Kit", "doi": "10.5281/zenodo.1"}, fetch)[0] == "doi_mismatch"


def test_openalex_limit_reported_after_fallback(good_dir):
    from deskcheck.net import RateLimited

    def fetch(url):
        if "openalex" in url:
            raise RateLimited("api.openalex.org: retry in 600s")
        if "dblp" in url:
            return json.dumps({"result": {"hits": {"hit": [{"info": {"title": "Attention Is All You Need"}}]}}})
        return None

    ctx = Context(rules=load_rules("icml2027"), project=load_project(good_dir), network=True, fetch=fetch)
    finding, = citations.run(ctx)
    assert finding.severity == "info" and "OpenAlex" in finding.message
    assert "DESKCHECK_OPENALEX_KEY" in finding.hint
    assert ctx.extras["citation_stats"]["verified"] == 1


def test_norm_strips_bibtex_markup():
    from deskcheck.checks.citations import norm

    expected = "convergence rates of sub sampled newton methods"
    assert norm("Convergence rates of sub-sampled {N}ewton methods") == expected
    assert norm(r"\emph{Deep} G\"{o}del") == "deep godel"


def test_doi_registered_under_short_title():
    def fetch(url):
        if "api.crossref.org/works/10.3115" in url:
            return json.dumps({"message": {"title": ["BLEU"]}})
        return None

    entry = {"title": "Bleu: a Method for Automatic Evaluation of Machine Translation",
             "doi": "10.3115/1073083.1073135"}
    assert verify(entry, fetch)[0] == "verified"


def test_href_title_keeps_link_as_url():
    from deskcheck.bib import parse_bib

    e = parse_bib(r"@article{a, title={\href{https://arxiv.org/abs/2405.16039}{MoEUT: Mixture-of-Experts}}}")["a"]
    assert e["title"] == "MoEUT: Mixture-of-Experts"
    assert e["url"] == "https://arxiv.org/abs/2405.16039"


def test_href_arxiv_title_verified_by_id():
    from deskcheck.bib import parse_bib

    def fetch(url):
        if "id_list=2405.16039" in url:
            return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                    "<title>MoEUT: Mixture-of-Experts Universal Transformers</title></entry></feed>")
        return None

    e = parse_bib(r"@article{a, title={\href{https://arxiv.org/abs/2405.16039}"
                  r"{MoEUT: Mixture-of-Experts Universal Transformers}}}")["a"]
    assert verify(e, fetch) == ("verified", "arxiv:2405.16039")


def test_apostrophes_kept_as_arxiv_indexes_them():
    from deskcheck.checks.citations import norm

    assert norm("Let's Verify Step by Step") == "lets verify step by step"


def test_registry_mathml_and_latex_math_ignored():
    found = ('Weak approximation of <mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML">'
             "<mml:mi>G</mml:mi></mml:math>-expectations")
    assert similar("Weak approximation of G-expectations", found) >= citations.MATCH
    assert similar(r"Event generator for $J/\psi$ and $\psi(2S)$ decay",
                   "Event generator for <mml:math>J</mml:math> and <mml:math>p</mml:math> decay") >= citations.MATCH


def test_added_or_dropped_title_prefix():
    assert similar("A Roadmap to Pluralistic Alignment", "Position: A Roadmap to Pluralistic Alignment") >= 0.9
    assert similar("Language Agents as Optimizable Graphs", "GPTSwarm: Language Agents as Optimizable Graphs") >= 0.9
    # a database record with an extra prefix is a different work
    assert similar("NeurIPS: Datasets and Benchmarks Track", "Datasets and Benchmarks Track") < 0.9
    long_ = "A Proof of the Optimality of the Shortest Remaining Processing Time Discipline"
    assert similar(long_, "Letter to the Editor—" + long_) >= 0.9
    assert similar("Pre-training", "BERT: Pre-training") < 0.9  # too short to trust


def test_trailing_year_not_searched():
    def fetch(url):
        assert "2020" not in url
        if "crossref" in url:
            return json.dumps({"message": {"items": [{"title": ["Scaling Laws for Neural Language Models"]}]}})
        return None

    assert verify({"title": "Scaling laws for neural language models, 2020"}, fetch)[0] == "verified"
    assert citations.search_title("Findings of WMT 2019") == "Findings of WMT 2019"


def test_unverified_book_is_info_not_warning(tmp_path):
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}\\cite{knuth,x}"
                                       "\\bibliography{refs}\\end{document}")
    (tmp_path / "refs.bib").write_text("@book{knuth, title={Seminumerical Algorithms}}\n"
                                       "@article{x, title={An article nobody indexed at all}}\n")
    ctx = Context(rules=load_rules("icml2027"), project=load_project(tmp_path), network=True,
                  fetch=lambda url: None)
    by_sev = {f.severity: f for f in citations.run(ctx)}
    assert "often not indexed" in by_sev["info"].message and "knuth" in by_sev["info"].message
    assert "[x]" in by_sev["warning"].message


def test_skipped_references_are_reported_not_dropped(tmp_path):
    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\\begin{document}\\cite{hfdata,notitle,paper,down}"
        "\\bibliography{refs}\\end{document}")
    (tmp_path / "refs.bib").write_text(
        "@misc{hfdata, title={A dataset card}, howpublished={\\url{https://huggingface.co/datasets/x/y}}}\n"
        "@article{notitle, author={Doe, Jane}, year={2025}}\n"
        "@article{paper, title={Attention Is All You Need}}\n"
        "@article{down, title={A paper whose lookups all fail}}\n")

    def fetch(url):
        if "fail" in urllib.parse.unquote(url).lower():
            raise ConnectionError("source down")
        if "crossref" in url:
            return json.dumps({"message": {"items": [{"title": ["Attention Is All You Need"]}]}})
        return None

    ctx = Context(rules=load_rules("aclarr2027"), project=load_project(tmp_path), network=True, fetch=fetch)
    text = " | ".join(f.message for f in citations.run(ctx))
    assert "not checked (web page, dataset, software or other @misc entry): [hfdata]" in text
    assert "not checked (no title in the .bib entry): [notitle]" in text
    assert "not checked (network error): [down]" in text
    assert ctx.extras["citation_stats"]["verified"] == 1
    assert ctx.extras["citation_stats"]["not_checked"] == 2


def test_misc_with_arxiv_id_or_doi_is_looked_up(tmp_path):
    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\\begin{document}\\cite{ax,dx,plain,axdown}\\bibliography{refs}\\end{document}")
    (tmp_path / "refs.bib").write_text(
        "@misc{ax, title={Attention Is All You Need}, eprint={1706.03762}, archivePrefix={arXiv}}\n"
        "@misc{dx, title={A Dataset Paper}, doi={10.5281/zenodo.1}}\n"
        "@misc{plain, title={A dataset card}, url={https://huggingface.co/datasets/x/y}}\n"
        "@misc{axdown, title={Another arXiv paper}, howpublished={arXiv:2401.00001}}\n")

    def fetch(url):
        if "2401.00001" in url or "Another" in urllib.parse.unquote(url):
            raise ConnectionError("arXiv down")
        if "id_list=1706.03762" in url:
            return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Attention Is All You Need'
                    '</title></entry></feed>')
        if "api.datacite.org/dois/10.5281" in url:
            return json.dumps({"data": {"attributes": {"titles": [{"title": "A Dataset Paper"}]}}})
        return None

    ctx = Context(rules=load_rules("aclarr2027"), project=load_project(tmp_path), network=True, fetch=fetch)
    findings = citations.run(ctx)
    text = " | ".join(f.message for f in findings)
    assert ctx.extras["citation_stats"]["verified"] == 2                  # @misc with arXiv id, @misc with DOI
    assert "@misc entry): [plain]" in text                                # neither: not checked
    assert "not checked (network error): [axdown]" in text                # lookup failed: not checked, no flag
    assert not any(f.severity == "error" for f in findings)


def test_bbl_without_bib_is_info_not_warning(tmp_path):
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}\\cite{a}\\bibliography{refs}"
                                       "\\end{document}")
    ctx = Context(rules=load_rules("aclarr2027"), project=load_project(tmp_path), network=False)
    assert [f.severity for f in citations.run(ctx)] == ["warning"]          # nothing at all: a real problem
    (tmp_path / "main.bbl").write_text("\\begin{thebibliography}{1}\\bibitem{a} A.\\end{thebibliography}")
    finding, = citations.run(Context(rules=load_rules("aclarr2027"), project=load_project(tmp_path), network=False))
    assert finding.severity == "info" and "only a .bbl" in finding.message
