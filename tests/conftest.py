import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "broken-paper"


@pytest.fixture
def example_dir():
    return EXAMPLE


GOOD_TEX = r"""\documentclass{article}
\usepackage{icml2027}
\begin{document}
\section{Introduction}
We build on \cite{vaswani2017attention}.
\section*{Impact Statement}
None.
\section*{AI Disclosure Statement}
We used an LLM to polish grammar.
\bibliography{refs}
\end{document}
"""

GOOD_BIB = """@inproceedings{vaswani2017attention,
  title = {Attention Is All You Need},
  year = {2017}
}
"""


@pytest.fixture
def good_dir(tmp_path):
    (tmp_path / "main.tex").write_text(GOOD_TEX)
    (tmp_path / "refs.bib").write_text(GOOD_BIB)
    return tmp_path


class FakeWeb:
    """Answers the four bibliographic APIs from a dict of known titles."""

    def __init__(self, titles=(), dois=None):
        self.titles = list(titles)
        self.dois = dois or {}
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if "api.crossref.org/works/" in url:
            doi = url.split("/works/", 1)[1]
            if doi not in self.dois:
                return None
            return json.dumps({"message": {"title": [self.dois[doi]]}})
        if "openalex" in url:
            return json.dumps({"results": [{"title": t} for t in self.titles]})
        if "dblp" in url:
            return json.dumps({"result": {"hits": {"hit": []}}})
        if "arxiv" in url:
            return '<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
        return None


@pytest.fixture
def fake_web():
    return FakeWeb
