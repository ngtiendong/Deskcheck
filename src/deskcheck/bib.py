"""Small, forgiving BibTeX parser (no dependency)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict

ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.I)


def _read_value(s: str, i: int):
    while i < len(s) and s[i].isspace():
        i += 1
    if i >= len(s):
        return "", i
    if s[i] == "{":
        depth, j = 0, i
        while j < len(s):
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    return s[i + 1: j], j + 1
            j += 1
        return s[i + 1:], len(s)
    if s[i] == '"':
        j = i + 1
        while j < len(s) and not (s[j] == '"' and s[j - 1] != "\\"):
            j += 1
        return s[i + 1: j], j + 1
    j = i
    while j < len(s) and s[j] not in ",}\n":
        j += 1
    return s[i:j].strip(), j


def parse_bib(text: str) -> Dict[str, dict]:
    entries: Dict[str, dict] = {}
    for m in ENTRY_RE.finditer(text):
        etype, key = m.group(1).lower(), m.group(2)
        if etype in ("comment", "preamble", "string"):
            continue
        fields = {"ENTRYTYPE": etype, "ID": key}
        i = m.end()
        while i < len(text):
            while i < len(text) and text[i] in " \t\r\n,":
                i += 1
            if i >= len(text) or text[i] == "}" or text[i] == "@":
                break
            fm = re.match(r"([A-Za-z_\-]+)\s*=\s*", text[i:])
            if not fm:
                break
            name = fm.group(1).lower()
            val, i = _read_value(text, i + fm.end())
            href = HREF_RE.search(val)
            if href and "url" not in fields:
                # title = {\href{https://arxiv.org/abs/...}{Title}}: keep the link as the entry's url
                fields["url"] = href.group(1)
            fields[name] = clean(val)
        entries[key] = fields
    return entries


HREF_RE = re.compile(r"\\href\s*\{([^}]*)\}")


def clean(value: str) -> str:
    value = HREF_RE.sub("", value)
    value = re.sub(r"\\[a-zA-Z]+\s*\{([^}]*)\}", r"\1", value)
    value = value.replace("{", "").replace("}", "").replace("\\&", "&")
    return re.sub(r"\s+", " ", value).strip()


def load_bibs(paths) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for p in paths:
        for k, v in parse_bib(Path(p).read_text(encoding="utf-8", errors="replace")).items():
            v["_file"] = Path(p).name
            out.setdefault(k, v)
    return out
