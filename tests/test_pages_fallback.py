import pytest

from deskcheck.checks import pages
from deskcheck.context import Context
from deskcheck.latex import Project


@pytest.fixture
def ctx(tmp_path):
    main = tmp_path / "main.tex"
    main.write_text(r"\documentclass{article}")
    main.with_suffix(".log").write_text("Output written on main.pdf (1\n2 pages, 34567 bytes).\n")
    rules = {"page_limit": {"main_body": 8, "stop_headings": ["References", "Impact Statement"]}}
    return Context(rules, project=Project(tmp_path, main))


def test_over_limit(ctx, tmp_path):
    (tmp_path / "main.aux").write_text(
        r"\@writefile{toc}{\contentsline {section}{\numberline {5}References}{10}{section.5}}"
    )
    finding, = pages.run(ctx)
    assert finding.severity == "warning"
    assert finding.message == "No PDF found; from main.log/main.aux the main body ends around page 10 of 12 (limit 8)."
    assert finding.hint == "Compile the PDF and re-run for an exact check."


def test_under_limit(ctx, tmp_path):
    (tmp_path / "main.aux").write_text(
        r"\@writefile{toc}{\contentsline {section}{REFERENCES}{7}{section.5}}" "\n"
        r"\newlabel{sec:impact}{{4}{6}{Impact Statement}{section.4}{}}"
    )
    finding, = pages.run(ctx)
    assert finding.severity == "info"
    assert "around page 6 of 12" in finding.message


def test_log_only(ctx):
    finding, = pages.run(ctx)
    assert finding.severity == "info"
    assert "main.log" in finding.message
    assert "12 pages total" in finding.message
    assert "main body" not in finding.message


def test_no_log(ctx, tmp_path):
    (tmp_path / "main.log").unlink()
    finding, = pages.run(ctx)
    assert finding.message == "No PDF found, so the page limit was not checked."


def test_at_limit(ctx, tmp_path):
    (tmp_path / "main.aux").write_text(r"\@writefile{toc}{\contentsline {section}{REFERENCES}{8}{section.5}}")
    finding, = pages.run(ctx)
    assert finding.severity == "info"
    assert "around page 8 of 12" in finding.message
