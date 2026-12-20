import json

import pytest

from deskcheck import __version__, cli
from deskcheck.findings import Finding


def test_github(example_dir, monkeypatch, capsys):
    monkeypatch.chdir(example_dir.parent)
    assert cli.main([str(example_dir), "--offline", "--format", "github"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(
        line.startswith("::error file=broken-paper/main.tex,line=3,title=deskcheck [style]::") and " — " in line
        for line in lines
    )
    assert any(line.startswith("::warning file=") for line in lines)
    assert any(line.startswith("::notice title=deskcheck [pages]::") for line in lines)
    assert lines[-1].endswith("warning(s)")


def test_github_escaping():
    finding = Finding("a:b,c", "error", "100%:,\r\nnext", file="x%,:\r\n.tex", hint="fix\n%")
    assert finding.annotation() == (
        "::error file=x%25%2C%3A%0D%0A.tex,title=deskcheck [a%3Ab%2Cc]::100%25:,%0D%0Anext — fix%0A%25"
    )


def test_sarif(example_dir, monkeypatch, capsys):
    monkeypatch.chdir(example_dir.parent)
    assert cli.main([str(example_dir), "--offline", "--format", "sarif"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["version"] == "2.1.0"
    assert data["$schema"] == "https://json.schemastore.org/sarif-2.1.0.json"
    (run,) = data["runs"]
    driver = run["tool"]["driver"]
    assert driver["name"] == "deskcheck"
    assert driver["version"] == __version__
    results = run["results"]
    assert sorted(rule["id"] for rule in driver["rules"]) == sorted({r["ruleId"] for r in results})
    assert {r["level"] for r in results} == {"error", "warning", "note"}
    assert any(
        r["level"] == "error"
        and " — " in r["message"]["text"]
        and r.get("locations")
        == [{"physicalLocation": {"artifactLocation": {"uri": "broken-paper/main.tex"}, "region": {"startLine": 3}}}]
        for r in results
    )


@pytest.mark.parametrize("flags", [["--json"], ["--format", "json"]])
def test_json(example_dir, capsys, flags):
    assert cli.main([str(example_dir), "--offline", *flags]) == 1
    assert json.loads(capsys.readouterr().out)["summary"]["error"] > 0


@pytest.mark.parametrize("fmt", ["text", "json", "github", "sarif"])
def test_exit_codes(good_dir, fmt):
    args = [str(good_dir), "--offline", "--format", fmt, "--only", "style"]
    assert cli.main(args) == 0
    with (good_dir / "main.tex").open("a") as tex:
        tex.write(r"\usepackage{geometry}")
    assert cli.main(args) == 0
    assert cli.main([*args, "--strict"]) == 1
