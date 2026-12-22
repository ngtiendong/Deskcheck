"""Minimal LaTeX project loader: finds the main file, inlines \\input/\\include and
keeps a map from each flattened line back to its source file and line."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

INPUT_RE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")
COMMENT_RE = re.compile(r"(?<!\\)%.*$")
CITE_RE = re.compile(r"\\(?:no)?cite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]+)\}")
BIB_RE = re.compile(r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")


def find_package(text: str, pkg: str) -> Optional[re.Match[str]]:
    pat = re.compile(r"\\usepackage\s*(\[([^\]]*)\])?\s*\{[^}]*\b" + re.escape(pkg) + r"\b[^}]*\}")
    return pat.search(text)


@dataclass
class Line:
    text: str          # comment-stripped text
    raw: str           # original text
    file: str
    lineno: int


@dataclass
class Project:
    root: Path
    main: Path
    lines: List[Line] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    def locate(self, offset: int) -> Tuple[str, int]:
        """Map a character offset in self.text to (file, line)."""
        line_idx = self.text.count("\n", 0, offset)
        ln = self.lines[min(line_idx, len(self.lines) - 1)]
        return ln.file, ln.lineno

    def cited_keys(self) -> List[str]:
        keys: List[str] = []
        for m in CITE_RE.finditer(self.text):
            for k in m.group(1).split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
        return keys

    def bib_files(self) -> List[Path]:
        out: List[Path] = []
        for m in BIB_RE.finditer(self.text):
            for name in m.group(1).split(","):
                name = name.strip()
                if not name:
                    continue
                p = (self.main.parent / name)
                if p.suffix != ".bib":
                    p = p.with_suffix(".bib")
                if p.exists() and p not in out:
                    out.append(p)
        if not out:  # fall back to every .bib in the project
            out = sorted(self.root.rglob("*.bib"))
        return out


def strip_comment(line: str) -> str:
    return COMMENT_RE.sub("", line)


def find_main(root: Path) -> Optional[Path]:
    if root.is_file():
        return root
    candidates = []
    for p in sorted(root.rglob("*.tex")):
        try:
            t = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "\\documentclass" in t and "\\begin{document}" in t:
            candidates.append(p)
    if not candidates:
        return None
    for preferred in ("main.tex", "paper.tex"):
        for c in candidates:
            if c.name == preferred:
                return c
    return candidates[0]


def _resolve(base: Path, name: str) -> Optional[Path]:
    p = base / name
    for cand in (p, p.with_suffix(".tex") if p.suffix != ".tex" else p):
        if cand.exists():
            return cand
    return None


def load_project(path: Path) -> Project:
    path = Path(path)
    main = find_main(path)
    if main is None:
        raise FileNotFoundError(f"No main .tex file (with \\documentclass and \\begin{{document}}) under {path}")
    root = path if path.is_dir() else main.parent
    proj = Project(root=root, main=main)
    _inline(proj, main, set(), depth=0)
    return proj


def _inline(proj: Project, file: Path, seen: set, depth: int) -> None:
    if depth > 20 or file in seen:
        return
    seen.add(file)
    rel = str(file.relative_to(proj.root)) if proj.root in file.parents or file == proj.root else file.name
    for i, raw in enumerate(file.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        text = strip_comment(raw)
        m = INPUT_RE.search(text)
        if m:
            child = _resolve(proj.main.parent, m.group(1).strip())
            before, after = text[: m.start()], text[m.end():]
            if before.strip():
                proj.lines.append(Line(before, raw, rel, i))
            if child is not None:
                _inline(proj, child, seen, depth + 1)
            if after.strip():
                proj.lines.append(Line(after, raw, rel, i))
            continue
        proj.lines.append(Line(text, raw, rel, i))
