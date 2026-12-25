from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import List, Optional

from . import __version__
from .checks import ALL
from .context import Context
from .deadlines import upcoming
from .findings import Finding, Report
from .latex import load_project
from .rules import available_venues, detect_venue, load_rules

COLORS = {"error": "\033[31m", "warning": "\033[33m", "info": "\033[36m"}
ICON = {"error": "✗", "warning": "!", "info": "·"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deskcheck",
                                description="Find what gets your paper desk-rejected before reviewers do.")
    p.add_argument("path", nargs="?", default=".", help="LaTeX project folder, main .tex file, or a PDF")
    p.add_argument("--venue", default=None,
                   help=f"venue rules id or a YAML file ({', '.join(available_venues())}), "
                        "auto-detected from the style file by default")
    p.add_argument("--short", action="store_true", help="use the venue's short-paper page limit")
    p.add_argument("--pdf", help="compiled PDF (default: <main>.pdf next to the main .tex)")
    p.add_argument("--compile", action="store_true", help="run latexmk first to build the PDF")
    p.add_argument("--offline", action="store_true", help="skip reference lookups (no network)")
    p.add_argument("--check-authors", action="store_true",
                   help="experimental, off by default: warn when a BibTeX author list differs from the matched record "
                   "by more than 1 author or more than 20%% of the authors (ACL ARR's rule)")
    p.add_argument("--only", help="comma-separated checks to run: " + ",".join(ALL))
    p.add_argument("--format", choices=("text", "json", "github", "sarif"), default="text",
                   help="output format (default: text)")
    p.add_argument("--json", dest="format", action="store_const", const="json", help="alias for --format json")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--no-tip", action="store_true",
                   help="do not print the one-line note about starring or reporting false positives")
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
    path = Path(args.path)
    project = None if path.suffix.lower() == ".pdf" else load_project(path)
    auto = args.venue is None and project is not None
    detected = detect_venue(project.text) if auto else None
    venue = args.venue if args.venue is not None else detected or "icml2027"
    rules = load_rules(venue)
    if args.short:
        limits = rules.get("page_limit", {})
        if "short" not in limits:
            raise SystemExit(f"Venue '{venue}' has no short-paper limit for --short.")
        limits["main_body"] = limits["short"]
    ctx = Context(rules=rules, project=project, network=not args.offline,
                  check_authors=getattr(args, "check_authors", False))
    if project is None:
        ctx.pdf = path
    elif args.compile:
        ctx.pdf = _compile(project.main)
    if args.pdf:
        ctx.pdf = Path(args.pdf)
    elif ctx.pdf is None and ctx.project is not None:
        guess = ctx.project.main.with_suffix(".pdf")
        if guess.exists():
            ctx.pdf = guess
    report = Report(venue=rules.get("name", venue))
    if detected:
        package = rules["style"]["package"]
        report.add(Finding("venue", "info", f"Venue detected from \\usepackage{{{package}}}: {report.venue}."))
    elif auto:
        report.add(Finding("venue", "info",
                           f"Could not detect the venue from the style file; using {report.venue}.",
                           hint=f"Pass --venue <id> (available: {', '.join(available_venues())})"))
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
        names = {"not_checked": "not checked"}
        lines.append("References: " + ", ".join(f"{names.get(k, k)} {v}" for k, v in stats.items() if v))
    nxt = [d for d in report.extras.get("deadlines", []) if not d["passed"]]
    if nxt:
        d = nxt[0]
        lines.append(f"Next deadline: {d['name']} in {d['days_left']} day(s) ({d['date'][:10]}, AoE)")
    lines.append(f"{report.count('error')} error(s), {report.count('warning')} warning(s)")
    return "\n".join(lines)


def _venue_template(venue: str) -> str:
    template = resources.files("deskcheck") / "rules" / "icml2027.yaml"
    text = template.read_text(encoding="utf-8")
    lines = [
        f"# {venue} submission rules. TODO: replace every value and give the official source for each "
        "(see CONTRIBUTING.md).",
        f"id: {venue}",
        f"name: {venue[:-4].upper()} {venue[-4:]}",
    ]
    # Keep the example rules and their explanatory comments intact.
    section = ""
    for line in text[text.index("sources:"):].splitlines():
        if line and not line.startswith((" ", "#")):
            section = line.partition(":")[0]
            if section in {"page_limit", "paper_size", "style", "required_sections"}:
                line += "  # TODO"
        elif section == "sources":
            line = re.sub(r"(: )https?://\S+", r'\1"TODO: official URL"', line)
        elif section == "deadlines":
            line = re.sub(r'^(\s+date: )"[^"]+"', r'\1"TODO"', line)
        lines.append(line)
    return "\n".join(lines) + "\n"


def _init_venue(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(prog="deskcheck init-venue", description="Create a venue rules YAML file.")
    parser.add_argument("id", help="venue and year, e.g. neurips2027")
    parser.add_argument("--out", type=Path, metavar="DIR", help="output directory")
    parser.add_argument("--force", action="store_true", help="overwrite existing rules")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9_]*\d{4}", args.id):
        parser.error("invalid venue id: expected ^[a-z][a-z0-9_]*\\d{4}$ (e.g. neurips2027)")

    rules = Path("src/deskcheck/rules")
    directory = args.out or (rules if rules.is_dir() else Path("."))
    path = directory / f"{args.id}.yaml"
    content = _venue_template(args.id)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with path.open("w" if args.force else "x", encoding="utf-8") as output:
            output.write(content)
    except FileExistsError:
        print(f"{path} already exists. Use --force to overwrite.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"deskcheck init-venue: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {path}")
    print("Fill in the TODOs, then run:")
    print(f"  deskcheck paper/ --venue {shlex.quote(str(path))}")
    print("  pytest")
    return 0


TIP = ("No errors. If deskcheck helped, a star on GitHub helps other authors find it, and false-positive "
       "reports help even more: https://github.com/ngtiendong/Deskcheck (hide this with --no-tip)")


def show_tip(report, args, interactive: bool) -> bool:
    """One line, only for a person at a terminal, only when the paper has no errors, never in CI."""
    return (interactive and not report.count("error") and not args.no_tip
            and not os.environ.get("CI") and not os.environ.get("DESKCHECK_NO_TIP"))


def main(argv: Optional[List[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "init-venue":
        return _init_venue(argv[1:])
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
        if show_tip(report, args, sys.stdout.isatty()):
            print(TIP)
    if report.count("error") or (args.strict and report.count("warning")):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
