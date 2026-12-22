"""Build the offline documentation from the same venue rules as the CLI."""
import argparse
import json
import re
import shutil
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import urljoin

import yaml

from deskcheck.rules import available_venues, load_rules

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://ngtiendong.github.io/Deskcheck/"
REPO = "https://github.com/ngtiendong/Deskcheck"
PYPI = "https://pypi.org/project/deskcheck/"
IMAGE = "https://raw.githubusercontent.com/ngtiendong/Deskcheck/main/docs/social-preview.png"
AI = "icml-2027-ai-disclosure-statement.html"
REFS = "check-latex-references.html"
RUN = '<pre class="command"><code>uvx deskcheck paper/</code></pre>'
SOURCES = {
    "cfp": "Call for papers",
    "author_instructions": "Author instructions",
    "genai_policy": "Generative AI policy",
    "arr_cfp": "ARR call for papers",
    "formatting": "Formatting guide",
    "author_checklist": "Author checklist",
    "style_files": "Style files",
}


@dataclass
class Page:
    path: str
    label: str
    title: str
    description: str
    checked: str
    body: str

    @property
    def url(self):
        return BASE if self.path == "index.html" else BASE + self.path


def read_venue(venue):
    path = ROOT / "src" / "deskcheck" / "rules" / f"{venue}.yaml"
    rules = load_rules(str(path))
    raw = path.read_text(encoding="utf-8")
    checked = re.search(r"^#.*\bChecked (\d{4}-\d{2}-\d{2})", raw, re.MULTILINE)
    if not checked:
        raise ValueError(f"Missing 'Checked YYYY-MM-DD' in {path}")
    rules["checked"] = date.fromisoformat(checked[1]).isoformat()

    # The CLI's notes are strings. Use their YAML end marks to pick up source
    # keys in trailing comments without relying on the order or wording of notes.
    nodes = {key.value: value for key, value in yaml.compose(raw, Loader=yaml.SafeLoader).value}
    rules["note_sources"] = []
    for note in nodes["notes"].value:
        tail = raw[note.end_mark.index:].partition("\n")[0]
        key = tail.partition("#")[2].strip()
        rules["note_sources"].append(key or "cfp")
    return rules


def source(rules, key):
    href = escape(rules["sources"][key])
    return f'<a class="source" href="{href}">{escape(SOURCES.get(key, key))}</a>'


def aoe(value):
    if "T" not in value:
        return date.fromisoformat(value).isoformat()
    when = datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=-12)))
    return when.strftime("%Y-%m-%d %H:%M")


def checklist(rules):
    name = rules["name"]
    slug = re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")
    icml = rules["id"] == "icml2027"
    limits = rules["page_limit"]
    style = rules["style"]
    anon = rules["anonymity"]
    refs = rules["sources"]
    instructions = "author_instructions" if "author_instructions" in refs else "cfp"
    length = "arr_cfp" if "arr_cfp" in refs else instructions
    size = "formatting" if "formatting" in refs else instructions
    package = "style_files" if "style_files" in refs else instructions
    review = "author_checklist" if "author_checklist" in refs else instructions

    pages = f'Main body: <strong>{limits["main_body"]} pages</strong> maximum.'
    if "short" in limits:
        pages = (f'Long papers: <strong>{limits["main_body"]} pages</strong> maximum. '
                 f'Short papers: <strong>{limits["short"]} pages</strong> maximum. '
                 f'For short papers run <code>uvx deskcheck paper/ --venue {escape(rules["id"])} --short</code>.')
    headings = ", ".join(escape(h) for h in limits["stop_headings"])
    paper = {"letter": "US letter", "a4": "A4"}[rules["paper_size"]]
    required = style.get("required_options", [])
    options = f'[{",".join(required)}]' if required else ""
    latex = escape(r"\usepackage" + options + "{" + style["package"] + "}")
    forbidden = " or ".join(f"<code>[{escape(o)}]</code>" for o in style.get("forbidden_options", []))
    details = ""
    if "review" in required:
        details = (" The <code>[review]</code> option hides names and adds line numbers. "
                   "Omitting it produces the camera-ready version with author names.")
    if forbidden:
        details += f" Avoid {forbidden} for review to keep author names hidden."
    sections = []
    for section in rules["required_sections"]:
        placement = " Place it before the references." if section.get("before_references") else ""
        sections.append(f'<li><strong>{escape(section["name"])}</strong> is required.{placement} '
                        f'{source(rules, section.get("source", instructions))}</li>')
    if icml:
        sections.append(f'<li><a href="{AI}">How to write and place the AI disclosure</a> '
                        f'{source(rules, "genai_policy")}</li>')

    anonymity = "Remove identifying details, grant numbers and links to public code repositories."
    if anon["forbid_acknowledgements"]:
        anonymity += " Omit acknowledgements during review."
    hosts = ", ".join(f"<code>{escape(h)}</code>" for h in anon["allowed_link_hosts"])
    deadlines = "".join(
        f'<tr><td>{escape(d["name"])} {source(rules, d.get("source", "cfp"))}</td>'
        f'<td>{aoe(d["date"])}</td></tr>' for d in rules["deadlines"]
    )
    notes = "".join(f"<li>{escape(note)} {source(rules, key)}</li>"
                    for note, key in zip(rules["notes"], rules["note_sources"], strict=True))
    ordered = ", ".join(escape(s["name"]) for s in rules["required_sections"] if s.get("before_references"))
    placement_check = f" It checks that {ordered} comes before references or appendices." if ordered else ""
    unordered = ", ".join(escape(s["name"]) for s in rules["required_sections"] if not s.get("before_references"))
    if unordered:
        placement_check += f" It skips the placement check for {unordered}."
    ack_check = ", acknowledgements" if anon["forbid_acknowledgements"] else ""
    title = f"{name} submission checklist" + (" and desk-reject reasons" if icml else "")
    return Page(f"{slug}-checklist.html", name, title,
                f"Check {name} page limits, LaTeX style, required sections, anonymity and AoE deadlines. "
                "See which issues deskcheck flags automatically.", rules["checked"], f"""
<h2>Page limit and format</h2>
<ul>
<li>{pages} {source(rules, length)}</li>
<li>End matter is excluded. deskcheck stops counting at the first of these headings:
{headings}. A partial page of main text counts as a page. {source(rules, length)}</li>
<li>Use <strong>{paper}</strong> paper. {source(rules, size)}</li>
<li>Load <code>{latex}</code>.{details} {source(rules, package)}</li>
</ul>
<h2>Required sections</h2>
<ul>{"".join(sections)}</ul>
<h2>Anonymous review</h2>
<p>{anonymity} {source(rules, review)}</p>
<p>deskcheck skips these hosts when scanning for identifying links: {hosts}.
Check that the destination also protects your identity. {source(rules, review)}</p>
<h2>Deadlines</h2>
<p>All dates use Anywhere on Earth (AoE, UTC−12).</p>
<table><thead><tr><th>Event</th><th>Date (AoE)</th></tr></thead><tbody>{deadlines}</tbody></table>
<h2>Submission notes</h2>
<ul>{notes}</ul>
<h2>What deskcheck checks automatically</h2>
{RUN}
<ul>
<li>With the compiled PDF, deskcheck checks the main body length, paper size and identifying metadata.</li>
<li>In LaTeX it checks the style package, options and required headings.{placement_check}</li>
<li>It flags potential anonymity leaks such as emails, public repository links{ack_check} and grant numbers.
It also scans for hidden text and <a href="{REFS}">citation problems</a>.</li>
</ul>
<p>Review the content of each statement yourself. deskcheck reports upcoming deadlines but cannot confirm
that you have completed the submission steps.</p>""")


def disclosure(rules):
    return f"""
<p class="lead">Every ICML 2027 submission needs an AI Disclosure Statement, even if you made no substantive
use of generative AI. The statement is outside the page limit.</p>
<h2>Where to put it</h2>
<p>Use an unnumbered section before the References, alongside the Impact Statement and any
Acknowledgements. This placement satisfies both sets of instructions.</p>
<p>The {source(rules, "genai_policy")} allows the statement at the end of the paper on either side of the
references. The {source(rules, "author_instructions")} specify the unnumbered section before the References.</p>
<h2>What to include</h2>
<ul>
<li>Describe the research or writing tasks for which you used generative AI.</li>
<li>Where applicable, explain how you evaluated or verified the outputs you used.</li>
<li>Include any use that matters for understanding, reproducing or assessing the work.
You can omit full prompts and transcripts unless reproduction depends on them.</li>
</ul>
<p>Help with spelling, grammar or formatting needs no disclosure. If you made no substantive use,
the policy gives an example of how to say so in the required section.</p>
<p>If AI forms part of your method, describe that role in the main paper too. Examples include
annotation, evaluation and generating synthetic data.</p>
<h2>LaTeX template</h2>
<p>Replace all bracketed text with your own account. This example comes from deskcheck.
It is not official policy text.</p>
<pre><code>\\section*{{AI Disclosure Statement}}
[Describe the tasks and any material AI use, or state that there was no substantive use.]
[Explain how you checked the outputs, if applicable.]</code></pre>"""


REFERENCES = r"""
<p class="lead">A citation can compile cleanly and still point to the wrong paper. Check both the
citation key and the publication it identifies.</p>
<h2>Check the keys locally</h2>
<p>A renamed BibTeX key can leave <code>\cite{smith2026}</code> pointing to a missing entry.
Run the local checks to find missing keys without sending any queries.</p>
<pre><code>uvx deskcheck paper/ --offline</code></pre>
<p>For each missing key, compare the spelling in your <code>.tex</code> and <code>.bib</code> files.
Make sure the project loads the bibliography that contains the entry.</p>
<h2>Look up the cited papers</h2>
""" + RUN + """
<p>A copied DOI might belong to another article, or a title may still match an earlier draft.
deskcheck compares the title with DOI records from Crossref and DataCite. It can also check arXiv IDs
and search by title through Crossref, OpenAlex, DBLP and arXiv.</p>
<h2>Read the results</h2>
<ul>
<li><strong>DOI mismatch.</strong> Compare the reported title with the paper you meant to cite.
Copy the correct DOI from the publication, even if a title search found your paper.</li>
<li><strong>DOI not found.</strong> Check for stray punctuation and confirm the identifier with the publisher.</li>
<li><strong>Could not verify.</strong> Check the title against the original and add a DOI or arXiv ID if available.
Databases often miss theses and books. deskcheck says “could not verify”, never “fake”.</li>
</ul>
<h2>When a service is unavailable</h2>
<p>OpenAlex shares a free daily budget across users at the same IP address. If it runs out, retry the next day
or set <code>DESKCHECK_OPENALEX_KEY</code> to a <a href="https://openalex.org/settings/api">free API key</a>.</p>
<p>DBLP can respond with a bot check. deskcheck reports it as unreachable and uses the other sources.
Retry skipped lookups after a network error.</p>"""


def inline(text):
    """Render inline code and links in the FAQ, resolving repo-relative links."""
    parts = []
    start = 0
    for match in re.finditer(r"`([^`]+)`|\[([^]]+)\]\(([^)]+)\)", text):
        parts.append(escape(text[start:match.start()], quote=False))
        code, label, href = match.groups()
        if code:
            parts.append(f"<code>{escape(code)}</code>")
        else:
            url = urljoin(f"{REPO}/blob/main/docs/", href)
            parts.append(f'<a href="{escape(url)}">{escape(label)}</a>')
        start = match.end()
    parts.append(escape(text[start:], quote=False))
    return "".join(parts)


def faq(checked):
    markdown = (ROOT / "docs/FAQ.md").read_text(encoding="utf-8")
    heading, *blocks = re.split(r"\n\s*\n", markdown.strip())
    body = []
    for block in blocks:
        if block.startswith("## "):
            body.append(f"<h2>{inline(block[3:])}</h2>")
        elif block.startswith("- "):
            items = re.split(r"\n- ", block[2:])
            body.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
        else:
            body.append(f"<p>{inline(block)}</p>")
    return Page("faq.html", "FAQ", heading.removeprefix("# "),
                "How deskcheck chooses a venue, checks references, handles privacy and works offline. "
                "Learn to add rules or report an incorrect finding.", checked, "\n".join(body))


def home(venues, checked):
    links = "".join(f'<a href="{p.path}">{escape(p.label)} checklist</a>' for p in venues)
    return Page("index.html", "deskcheck", "deskcheck: desk-reject checker for ML and NLP papers",
                "Check LaTeX papers for page limits, missing sections, anonymity leaks and citation errors. "
                "Find ICML and ACL submission checklists and guides.", checked, rf"""
<p class="lead">Catch missing sections, formatting errors and anonymity leaks in your LaTeX project
before you submit.</p>
{RUN}
<div class="directory">
<section><h2>Submission checklists</h2>{links}</section>
<section><h2>Guides</h2><a href="{AI}">ICML AI Disclosure Statement</a>
<a href="{REFS}">Checking LaTeX references</a></section>
</div>
<h2>Install and run</h2>
<p>With <code>uv</code> installed, the command above runs deskcheck directly.
Replace <code>paper/</code> with your project folder. To install the command permanently, use pip.</p>
<pre><code>pip install deskcheck
deskcheck paper/</code></pre>
<p>Keep the compiled PDF beside the main <code>.tex</code> file, supply it with <code>--pdf</code>
or use <code>--compile</code> with latexmk. deskcheck detects the venue from your style file.
Use <code>--venue</code> to select it yourself.</p>
<h2>What deskcheck checks</h2>
<table><thead><tr><th>Check</th><th>What it catches</th></tr></thead>
<tbody>
<tr><td>Pages</td><td>Main text over the venue limit, counted from the compiled PDF.</td></tr>
<tr><td>Sections</td><td>Missing required statements and headings that come too late.</td></tr>
<tr><td>Anonymity</td><td>Author metadata, public repository links, email addresses, acknowledgements,
grant numbers and revealing self-citations.</td></tr>
<tr><td>Hidden text</td><td>White, tiny or transparent text and prompts targeting automated reviewers
in the LaTeX source.</td></tr>
<tr><td>Style</td><td>Incorrect paper size, package or review options, altered margins and
excessive negative <code>\vspace</code>.</td></tr>
<tr><td>Citations</td><td>Missing BibTeX keys, DOI mismatches and titles that need verification
against Crossref, DataCite, OpenAlex, DBLP or arXiv.</td></tr>
</tbody></table>
<p>Use <code>--offline</code> to skip online lookups.
See the <a href="faq.html">FAQ</a> for privacy details, venue detection and known limitations.</p>""")


def pages():
    rules = {key: read_venue(key) for key in available_venues()}
    icml = rules["icml2027"]
    # Use the oldest check date on shared pages to avoid overstating freshness.
    checked = min(r["checked"] for r in rules.values())
    venues = [checklist(r) for r in rules.values()]
    return [
        home(venues, checked),
        *venues,
        Page(AI, "AI disclosure", "ICML 2027 AI Disclosure Statement: what to write",
             "Find where to place the required ICML 2027 disclosure, what to include even without substantive "
             "AI use, and a LaTeX template.", icml["checked"], disclosure(icml)),
        Page(REFS, "References", "How to check LaTeX references before submission",
             "Find missing BibTeX keys, check titles and DOIs, interpret lookup warnings and use deskcheck offline.",
             checked, REFERENCES),
        faq(checked),
        Page("404.html", "", "Page not found | deskcheck",
             "Find the deskcheck documentation, venue checklists and guides for disclosures and references.",
             checked, '<p>This page could not be found. <a href="index.html">Return to the documentation</a>.</p>'),
    ]


def render(page, site):
    nav = []
    for item in site:
        if item.label:
            current = ' aria-current="page"' if item == page else ""
            nav.append(f'<a href="{item.path}"{current}>{escape(item.label)}</a>')
    title = escape(page.title)
    desc = escape(page.description)
    extra = illustration = ""
    if page.path == "index.html":
        data = {
            "@context": "https://schema.org", "@type": "SoftwareApplication",
            "name": "deskcheck", "applicationCategory": "DeveloperApplication",
            "operatingSystem": "macOS, Linux, Windows",
            "offers": {"@type": "Offer", "price": 0, "priceCurrency": "USD"},
            "url": page.url, "downloadUrl": PYPI,
        }
        extra = f'<script type="application/ld+json">{json.dumps(data)}</script>'
        illustration = (ROOT / "docs/manuscript.svg").read_text(encoding="utf-8")
    elif page.path == "404.html":
        # GitHub Pages serves the error document at arbitrary nested paths.
        extra = '<base href="/Deskcheck/"><meta name="robots" content="noindex">'
    command = "" if RUN in page.body else f"<aside><h2>Run deskcheck</h2>{RUN}</aside>"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
{extra}
<link rel="canonical" href="{page.url}">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{page.url}">
<meta property="og:image" content="{IMAGE}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{IMAGE}">
<link rel="stylesheet" href="site.css">
</head>
<body>
<header><nav aria-label="Documentation">{"".join(nav)}</nav></header>
<main>
{illustration}
<div class="date">Last checked: {page.checked}</div>
<h1>{title}</h1>
{page.body}
{command}
</main>
<footer>
<a href="{REPO}">GitHub</a> · <a href="{PYPI}">PyPI</a>
<p>deskcheck is an independent open-source tool, not affiliated with ICML, ACL, ACL Rolling Review or OpenReview.</p>
</footer>
</body>
</html>
"""


def build(out):
    site = pages()
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "docs/site.css", out / "site.css")
    urls = []
    for page in site:
        (out / page.path).write_text(render(page, site), encoding="utf-8")
        urls.append(f"<url><loc>{page.url}</loc><lastmod>{page.checked}</lastmod></url>")
    sitemap = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    (out / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("site"))
    build(parser.parse_args().out)
