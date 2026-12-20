from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from pypdf import PdfReader


class PdfInfo:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.reader = PdfReader(str(path))
        self._texts: Optional[List[str]] = None

    @property
    def num_pages(self) -> int:
        return len(self.reader.pages)

    def page_texts(self) -> List[str]:
        if self._texts is None:
            out = []
            for page in self.reader.pages:
                try:
                    out.append(page.extract_text() or "")
                except Exception:  # pragma: no cover - broken PDFs
                    out.append("")
            self._texts = out
        return self._texts

    def page_sizes_pt(self):
        return [(float(p.mediabox.width), float(p.mediabox.height)) for p in self.reader.pages]

    def metadata(self) -> dict:
        md = self.reader.metadata or {}
        return {str(k).lstrip("/"): str(v) for k, v in md.items() if v}
