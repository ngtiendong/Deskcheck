import pytest

from deskcheck.cli import build_parser, run
from deskcheck.latex import load_project
from deskcheck.rules import detect_venue


def check(path, *args):
    return run(build_parser().parse_args([str(path), "--offline", *args]))


def test_icml(good_dir):
    assert detect_venue(load_project(good_dir).text) == "icml2027"
    report = check(good_dir)
    assert report.venue == "ICML 2027"
    assert [f.message for f in report.findings if f.check == "venue"] == [
        r"Venue detected from \usepackage{icml2027}: ICML 2027."
    ]


def test_acl(good_dir):
    main = good_dir / "main.tex"
    main.write_text(main.read_text().replace("{icml2027}", "[review]{acl}"))
    assert detect_venue(load_project(main).text) == "aclarr2027"
    report = check(main)
    assert report.venue == "ACL 2027 (ARR)"
    assert any(f.check == "sections" and f.severity == "error" and "Limitations" in f.message for f in report.findings)
    message = r"Venue detected from \usepackage{acl}: ACL 2027 (ARR)."
    assert report.to_dict()["venue"] == report.venue
    assert f"::notice title=deskcheck [venue]::{message}" in report.to_github()
    results = report.to_sarif()["runs"][0]["results"]
    assert {"ruleId": "venue", "level": "note", "message": {"text": message}} in results


@pytest.mark.parametrize("packages", ["aclother", "icml2027,acl"])
def test_unknown_or_ambiguous(good_dir, packages):
    main = good_dir / "main.tex"
    main.write_text(main.read_text().replace("icml2027", packages))
    report = check(good_dir)
    assert report.venue == "ICML 2027"
    finding, = (f for f in report.findings if f.check == "venue")
    assert finding.severity == "info"
    assert "Could not detect the venue" in finding.message
    assert "Pass --venue <id>" in finding.hint
    assert "aclarr2027" in finding.hint


def test_explicit_override(good_dir):
    report = check(good_dir, "--venue", "aclarr2027")
    assert report.venue == "ACL 2027 (ARR)"
    assert not any(f.check == "venue" for f in report.findings)


def test_bare_pdf(tmp_path):
    report = check(tmp_path / "paper.pdf", "--only", "sections")
    assert report.venue == "ICML 2027"
    assert not report.findings
