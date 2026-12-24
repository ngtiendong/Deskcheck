import pytest
from pypdf import PdfWriter

from deskcheck.cli import build_parser, run
from deskcheck.pdf import PdfInfo


@pytest.fixture
def paper(tmp_path):
    path = tmp_path / "main.tex"
    path.write_text(r"""\documentclass[11pt]{article}
\usepackage[review]{acl}
\begin{document}
\section{Introduction}
Text.
\section{Conclusions}
Text.
\section*{Limitations}
\bibliography{refs}
\end{document}
""")
    return path


def check(path, *flags):
    args = build_parser().parse_args([str(path), "--venue", "aclarr2027", "--offline", *flags])
    return run(args).findings


def test_review_paper(paper):
    assert not [f for f in check(paper) if f.check in ("style", "sections") and f.severity == "error"]


@pytest.mark.parametrize("option", ["", "[final]", "[preprint]", "[review,final]"])
def test_review_required(paper, option):
    paper.write_text(paper.read_text().replace("[review]", option))
    errors = [f for f in check(paper) if f.check == "style" and f.severity == "error"]
    assert len(errors) == 1
    assert errors[0].hint == r"Use \usepackage[review]{acl} for submission."


@pytest.mark.parametrize("severity", ["error", "warning"])
def test_limitations(paper, severity):
    heading = r"\section*{Limitations}"
    text = paper.read_text().replace(heading, "")
    if severity == "warning":
        text = text.replace(r"\end{document}", heading + "\n" + r"\end{document}")
    paper.write_text(text)
    assert any(f.check == "sections" and f.severity == severity and "Limitations" in f.message for f in check(paper))


def blank_pdf(tmp_path, width, height, count=1):
    path = tmp_path / "main.pdf"
    writer = PdfWriter()
    for _ in range(count):
        writer.add_blank_page(width, height)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def test_short_limit(tmp_path, monkeypatch):
    pdf = blank_pdf(tmp_path, 595, 842, 6)
    monkeypatch.setattr(PdfInfo, "page_texts", lambda self: ["Body"] * 5 + ["Limitations"])
    long, = check(pdf, "--only", "pages")
    short, = check(pdf, "--only", "pages", "--short")
    assert long.severity == "info" and "5/8" in long.message
    assert short.severity == "error" and "limit is 4" in short.message


def test_unsupported_short(paper):
    with pytest.raises(SystemExit, match="--short"):
        check(paper, "--venue", "icml2027", "--short")


def test_a4_required(tmp_path):
    assert not check(blank_pdf(tmp_path, 595, 842), "--only", "style")
    error, = check(blank_pdf(tmp_path, 612, 792), "--only", "style")
    assert error.severity == "error" and "not A4" in error.message


def test_letterpaper_option_warned(paper):
    paper.write_text(paper.read_text().replace("[11pt]", "[11pt,letterpaper]"))
    warning, = check(paper, "--only", "style")
    assert warning.severity == "warning" and "A4" in warning.message
