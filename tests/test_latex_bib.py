from deskcheck.bib import parse_bib
from deskcheck.latex import load_project, strip_comment


def test_strip_comment_keeps_escaped_percent():
    assert strip_comment(r"50\% of runs % secret note") == r"50\% of runs "


def test_inlines_input_and_maps_lines(example_dir):
    proj = load_project(example_dir)
    assert proj.main.name == "main.tex"
    idx = proj.text.index("dominate sequence")
    f, ln = proj.locate(idx)
    assert f.endswith("intro.tex") and ln == 2


def test_cited_keys_in_order(example_dir):
    keys = load_project(example_dir).cited_keys()
    assert keys[:3] == ["vaswani2017attention", "smith2026quantum", "missingkey2024"]
    assert "doe2025tiny" in keys


def test_parse_bib_nested_braces_and_quotes():
    bib = parse_bib('@article{k1, title = {The {BERT} Model}, year = 2019, doi = "10.1/x"}')
    assert bib["k1"]["title"] == "The BERT Model"
    assert bib["k1"]["year"] == "2019"
    assert bib["k1"]["doi"] == "10.1/x"


def test_parse_bib_skips_comments():
    assert parse_bib("@comment{hello}\n@misc{a, title={T}}").keys() == {"a"}
