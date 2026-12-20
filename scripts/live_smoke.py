"""Hit the real bibliographic APIs with references whose answer is known."""
import sys

from deskcheck.checks.citations import verify
from deskcheck.net import http_get

CASES = [
    ({"title": "Attention Is All You Need"}, "verified"),
    ({"title": "Deep Residual Learning for Image Recognition", "doi": "10.1109/CVPR.2016.90"}, "verified"),
    ({"title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
      "eprint": "1810.04805", "archiveprefix": "arXiv"}, "verified"),
    ({"title": "Quantum Gradient Folding for Sub-Linear Transformer Pretraining",
      "doi": "10.1145/3065386"}, "doi_mismatch"),
    ({"title": "Zorblax Hypernetworks for Unicorn Detection in Imaginary Datasets"}, "unverified"),
]

bad = 0
for entry, want in CASES:
    try:
        got, detail = verify(entry, http_get)
    except (ConnectionError, ValueError) as exc:
        got, detail = "error", str(exc)
    ok = got == want
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {want:>13} <- {got:<13} {entry['title'][:60]} ({detail})")
sys.exit(1 if bad else 0)
