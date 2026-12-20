from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .checks import ALL
from .context import Context
from .deadlines import upcoming
from .findings import Report
from .latex import load_project
from .rules import available_venues, load_rules

COLORS = {"error": "\033[31m", "warning": "\033[33m", "info": "\033[36m"}
ICON = {"error": "✗", "warning": "!", "info": "·"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deskcheck",
                                description="Find what gets your paper desk-rejected before reviewers do.")
    p.add_argument("path", nargs="?", default=".", help="LaTeX project folder, main .tex file, or a PDF")
    p.add_argument("--venue", default="icml2027",
                   help=f"venue rules id or a YAML file ({', '.join(available_venues())})")
    p.add_argument("--pdf", help="compiled PDF (default: <main>.pdf next to the main .tex)")
    p.add_argument("--compile", action="store_true", help="run latexmk first to build the PDF")
    p.add_argument("--offline", action="store_true", help="skip reference lookups (no network)")
    p.add_argument("--only", help="comma-separated checks to run: " + ",".join(ALL))
    p.add_argument("--format", choices=("text", "json", "github", "sarif"), default="text",
                   help="output format (default: text)")
    p.add_argument("--json", dest="format", action="store_const", const="json", help="alias for --format json")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--version", action="version", version=f"deskcheck {__version__}")
    return p


def _compile(main: Path) -> Optional[Path]:
    if not shutil.which("latexmk"):
        print("latexmk not found; skipping --compile", file=sys.stderr)
        return None
    subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-quiet", main.name], cwd=main.parent,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    pdf = main.with_suffix(".pdf")
    return pdf if pdf.exists() else None


def run(args) -> Report:
    rules = load_rules(args.venue)
    path = Path(args.path)
    ctx = Context(rules=rules, network=not args.offline)
    if path.suffix.lower() == ".pdf":
        ctx.pdf = path
    else:
        ctx.project = load_project(path)
        if args.compile:
            ctx.pdf = _compile(ctx.project.main)
    if args.pdf:
        ctx.pdf = Path(args.pdf)
    elif ctx.pdf is None and ctx.project is not None:
        guess = ctx.project.main.with_suffix(".pdf")
        if guess.exists():
            ctx.pdf = guess
    report = Report(venue=rules.get("name", args.venue))
    only: List[str] = args.only.split(",") if args.only else list(ALL)
    for name in only:
        if name not in ALL:
            raise SystemExit(f"Unknown check '{name}'. Choose from: {', '.join(ALL)}")
        report.add(*ALL[name](ctx))
    report.extras.update(ctx.extras)
    report.extras["deadlines"] = upcoming(rules)
    if args.format in ("github", "sarif"):
        _set_output_paths(report, ctx)
    return report


def _set_output_paths(report: Report, ctx: Context) -> None:
    # Source lines use project-relative paths, but some checks give only a basename.
    project = ctx.project
    files = {}
    if project:
        files[project.main.name] = project.main
        if any(f.file and f.file.endswith(".bib") for f in report.findings):
            files.update({p.name: p for p in project.bib_files()})
    if ctx.pdf:
        files[ctx.pdf.name] = ctx.pdf
    for finding in report.findings:
        if not finding.file:
            continue
        path = files.get(finding.file)
        if path is None:
            path = (project.root if project else Path.cwd()) / finding.file
        try:
            finding.file = Path(os.path.relpath(path)).as_posix()
        except ValueError:  # Different drives on Windows
            finding.file = path.as_posix()


def render(report: Report, color: bool) -> str:
    def c(sev, s):
        return f"{COLORS[sev]}{s}\033[0m" if color else s

    lines = [f"deskcheck {__version__} · {report.venue}", ""]
    order = {"error": 0, "warning": 1, "info": 2}
    for f in sorted(report.findings, key=lambda f: (order[f.severity], f.check)):
        loc = f" ({f.file}:{f.line})" if f.file and f.line else (f" ({f.file})" if f.file else "")
        lines.append(c(f.severity, f"{ICON[f.severity]} [{f.check}] {f.message}") + loc)
        if f.hint:
            lines.append(f"    → {f.hint}")
    if not report.findings:
        lines.append("No problems found.")
    lines.append("")
    stats = report.extras.get("citation_stats")
    if stats:
        lines.append("References: " + ", ".join(f"{k} {v}" for k, v in stats.items() if v))
    nxt = [d for d in report.extras.get("deadlines", []) if not d["passed"]]
    if nxt:
        d = nxt[0]
        lines.append(f"Next deadline: {d['name']} in {d['days_left']} day(s) ({d['date'][:10]}, AoE)")
    lines.append(f"{report.count('error')} error(s), {report.count('warning')} warning(s)")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = run(args)
    except FileNotFoundError as e:
        print(f"deskcheck: {e}", file=sys.stderr)
        return 2
    if args.format == "github":
        print(report.to_github())
    elif args.format == "sarif":
        print(json.dumps(report.to_sarif(), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        color = sys.stdout.isatty() and not args.no_color and not os.environ.get("NO_COLOR")
        print(render(report, color))
    if report.count("error") or (args.strict and report.count("warning")):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
