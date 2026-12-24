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

from deskcheck import __version__
from deskcheck.rules import available_venues, load_rules

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://ngtiendong.github.io/Deskcheck/"
REPO = "https://github.com/ngtiendong/Deskcheck"
PYPI = "https://pypi.org/project/deskcheck/"
IMAGE = "https://raw.githubusercontent.com/ngtiendong/Deskcheck/main/docs/social-preview.png"
IMAGE_ALT = "deskcheck terminal output listing desk-reject problems found in a LaTeX paper for ICML 2027"
LICENSE = "https://opensource.org/licenses/MIT"
AI = "icml-2027-ai-disclosure-statement.html"
REFS = "hallucinated-references-check.html"
ARR_REFS = "https://aclrollingreview.org/references"
ARR_CFP = "https://aclrollingreview.org/cfp"
ICML_AUTHORS = "https://icml.cc/Conferences/2027/AuthorInstructions"
ICML_GENAI = "https://icml.cc/Conferences/2027/UseOfGenerativeAIByAuthors"
ICLR_REVIEW = "https://blog.iclr.cc/2026/03/31/a-retrospective-on-the-iclr-2026-review-process/"
# Date the site-only ARR text below (references page and ACL call-for-papers rules) was checked.
ARR_CHECKED = "2026-12-24"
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
    h1: str = ""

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


def cite(href, label):
    return f'<a class="source" href="{escape(href)}">{escape(label)}</a>'


# Site-only text for the ACL page. It describes ARR rules; it does not change what the CLI checks.
ARR_RULES = f"""
<h2>Rules from the ARR call for papers</h2>
<p>Checked against the {cite(ARR_CFP, "ARR call for papers")} on {ARR_CHECKED}.</p>
<table><thead><tr><th>Rule</th><th>Checked by deskcheck</th></tr></thead>
<tbody>
<tr><td>References: the call for papers lists “hallucitations” among common reasons for desk rejection.
ARR explains what counts on its {cite(ARR_REFS, "references page")}. {cite(ARR_CFP, "ARR call for papers")}</td>
<td>Partly. It looks up each reference, reports those it could not verify and flags DOIs that point
to another paper. See
<a href="{REFS}">how to check a paper for hallucinated references</a>.</td></tr>
<tr><td>Prompt injection: a paper that tries to manipulate machine readers, for example with prompt injection,
may be desk rejected. All text must be visible and written for human readers.
{cite(ARR_CFP, "ARR call for papers")}</td>
<td>Yes, in the LaTeX source: white, tiny or transparent text and text that reads like a prompt
for an AI reviewer.</td></tr>
<tr><td>Limitations: the paper needs a dedicated section titled Limitations, placed before the references.
{cite(ARR_CFP, "ARR call for papers")}</td>
<td>Yes. It checks that the section exists and comes before the references.</td></tr>
<tr><td>Limitations must not add new methods or results. {cite(ARR_CFP, "ARR call for papers")}</td>
<td>No. Read the section yourself.</td></tr>
</tbody></table>"""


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
    extra, checked = "", rules["checked"]
    if rules["id"] == "aclarr2027":
        extra, checked = ARR_RULES, max(checked, ARR_CHECKED)
    return Page(f"{slug}-checklist.html", name, title,
                f"Check {name} page limits, LaTeX style, required sections, anonymity and AoE deadlines. "
                "See which issues deskcheck flags automatically.", checked, f"""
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
{extra}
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


# Real output of deskcheck 0.1.2 on a test paper. Keep it verbatim.
REAL_OUTPUT = """deskcheck 0.1.2 · ACL 2027 (ARR)

✗ [anonymity] Link to a public code repository: https://github.com/janedoe/proj. (main.tex:8)
✗ [sections] Missing required section: Limitations. (main.tex)
✗ [style] \\usepackage{acl} without [review] builds the camera-ready version (author names shown, \
no line numbers). (main.tex:2)
! [anonymity] Email address in the paper: jane@uni.edu (main.tex:4)
! [anonymity] 'in our previous work' may reveal authorship. (main.tex:8)
! [citations] [a] DOI 10.1145/3065386 belongs to 'ImageNet classification with deep convolutional neural networks' \
(the title itself was found in openalex) (refs.bib)"""

ARR = cite(ARR_REFS, "ARR references page")

REFERENCES = f"""
<p class="lead">ACL Rolling Review (ARR) now treats some citation problems as grounds for desk rejection.
This page sums up ARR's rules, shows which ones deskcheck can check, and reports what we found
when we ran it on recent arXiv papers.</p>

<h2>What ARR counts as a citation problem</h2>
<p>The {cite(ARR_CFP, "ARR call for papers")} lists “hallucitations” among the common reasons for desk rejection.
ARR's {cite(ARR_REFS, "references page")} sorts citation problems into three groups.
We paraphrase it here; it was checked on {ARR_CHECKED}.</p>
<h3>Severe: chairs may recommend desk rejection</h3>
<ul>
<li>A reference that does not exist. {ARR}</li>
<li>A link, DOI or other identifier that leads to a different paper. {ARR}</li>
<li>More than one author, or more than 20% of the authors, listed incorrectly. {ARR}</li>
<li>A citation that misstates what the cited source says. {ARR}</li>
</ul>
<h3>Mild: a warning to fix in the camera-ready version</h3>
<ul>
<li>Small typos, as long as the reference still identifies one paper without doubt. {ARR}</li>
<li>Formatting problems in entries taken from Google Scholar, DBLP or Semantic Scholar. {ARR}</li>
<li>A URL that looks dead but has a copy on the Wayback Machine. {ARR}</li>
<li>An author list that matches one of several existing versions of the paper. {ARR}</li>
<li>A wrong year when several copies of the paper exist. {ARR}</li>
<li>Formatting errors caused by bugs in reference software such as Zotero, biblatex or BibTeX. {ARR}</li>
<li>Small inaccuracies in how a source is cited. {ARR}</li>
</ul>
<h3>Not a problem</h3>
<ul>
<li>Common abbreviations such as “ACL”, and a missing publisher. {ARR}</li>
</ul>
<h3>ARR's advice</h3>
<ul>
<li>Take BibTeX entries from official sources such as the ACL Anthology, OpenReview or arXiv,
not from Google Scholar. {ARR}</li>
<li>Give every reference its authors, year, title, and a URL or identifier. {ARR}</li>
<li>Do not use AI tools to format references. {ARR}</li>
<li>Make sure each reference supports the claim it is cited for. {ARR}</li>
</ul>

<h2>ICML 2027 and other venues</h2>
<p>ICML 2027's {cite(ICML_AUTHORS, "author instructions")} and its
{cite(ICML_GENAI, "policy on generative AI")} make authors responsible for their references.</p>
<p>ICLR 2026 desk-rejected 779 submissions. References that do not exist were one of the reasons.
{cite(ICLR_REVIEW, "ICLR 2026 review retrospective")}</p>

<h2>What deskcheck checks</h2>
<table><thead><tr><th>ARR problem</th><th>What deskcheck does</th></tr></thead>
<tbody>
<tr><td>Reference does not exist</td><td>Looks up each title in Crossref and OpenAlex, and in arXiv by title or
arXiv id. Looks up DOIs in Crossref and DataCite. It also tries DBLP, but DBLP's bot check usually blocks it.</td></tr>
<tr><td>Identifier leads to another paper</td><td>Flags a DOI whose registered title differs from the title
in your entry.</td></tr>
<tr><td>Wrong authors</td><td>Optional: <code>--check-authors</code> compares your author list with the record
that matched and warns, as ARR's rule says, when more than one author or more than 20% of the authors differ.
It is experimental and off by default. A list that matches another version of the paper is mild for ARR,
so check which version you cite.</td></tr>
<tr><td>Citation misstates the source</td><td>Not checked. A person has to read the source.</td></tr>
</tbody></table>
<p>“Could not verify” means that no database returned a match. It is not proof that something is wrong:
databases miss many kinds of work. deskcheck never calls a reference “fake”.</p>
<p>Books, theses and technical reports are often missing from the databases, so deskcheck reports them
as information only.</p>

<h2>Example output</h2>
<p>This is real output of deskcheck 0.1.2 on a test paper. The last line shows a DOI that belongs to
another paper, while the title in the entry was found elsewhere.</p>
<pre><code>{escape(REAL_OUTPUT, quote=False)}</code></pre>

<h2>What we found in 3,232 references from 238 arXiv papers</h2>
<p>We ran deskcheck on recent arXiv submissions in cs.LG, cs.CL and cs.CV from December 2026.
We sampled up to 15 references per paper from its <code>.bib</code> or <code>.bbl</code> file.</p>
<table><thead><tr><th>Result</th><th>References</th></tr></thead>
<tbody>
<tr><td>Verified</td><td>3,037</td></tr>
<tr><td>Could not verify</td><td>180</td></tr>
<tr><td>DOI points to another record</td><td>8</td></tr>
<tr><td>DOI not registered</td><td>7</td></tr>
<tr><td>Flagged in total</td><td>195 (6.0%)</td></tr>
</tbody></table>
<p>The scan also showed matching problems in deskcheck itself. After we fixed them,
121 of the 195 flagged references were still flagged.</p>
<p>We checked 30 of those 121 by hand:</p>
<ul>
<li>16 were real works missing from the databases: blog posts, model cards, a classic book,
small workshop proceedings, an old journal and an arXiv paper that had been renamed.</li>
<li>5 had real problems: 4 placeholder entries left over from LaTeX templates and 1 malformed DOI.</li>
<li>5 were reading errors in our scan script.</li>
<li>4 we could not decide.</li>
</ul>
<p>Limits of this scan:</p>
<ul>
<li>It covers one month of one slice of arXiv.</li>
<li>It sampled references instead of reading every one.</li>
<li>It counted <code>.bib</code> entries even when the paper did not cite them.</li>
<li>The databases miss whole kinds of work, such as blog posts and model cards.</li>
</ul>
<p>Most “could not verify” results are gaps in the databases, so read each one before you change anything.
A DOI that points to another paper is the result most worth fixing.</p>

<h2>How to run it</h2>
{RUN}
<ul>
<li><code>uvx deskcheck paper/ --offline</code> runs only the local checks, such as missing BibTeX keys,
and sends nothing.</li>
<li><code>uvx deskcheck paper/ --check-authors</code> also compares author lists (experimental).</li>
<li>OpenAlex shares a free daily budget across users at the same IP address. If it runs out, retry the next
day or set <code>DESKCHECK_OPENALEX_KEY</code> to a <a href="https://openalex.org/settings/api">free API key</a>.</li>
</ul>
<p>What leaves your machine: reference titles, DOIs and arXiv ids. Your email address is sent to Crossref
and OpenAlex only if you set <code>DESKCHECK_MAILTO</code>. See the <a href="faq.html">FAQ</a> for details.</p>"""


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
    return Page("index.html", "deskcheck", "Desk-reject checker for LaTeX papers | deskcheck",
                "Check LaTeX papers for page limits, missing sections, anonymity leaks and citation errors. "
                "Find ICML and ACL submission checklists and guides.", checked, rf"""
<p class="lead">Catch missing sections, formatting errors and anonymity leaks in your LaTeX project
before you submit.</p>
{RUN}
<div class="directory">
<section><h2>Submission checklists</h2>{links}</section>
<section><h2>Guides</h2><a href="{AI}">ICML AI Disclosure Statement</a>
<a href="{REFS}">Checking for hallucinated references</a></section>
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
<tr><td>Citations</td><td>Missing BibTeX keys, DOIs that point to another paper and titles that need
verification against Crossref, DataCite, OpenAlex, DBLP or arXiv. An optional, experimental author-list check.
See <a href="{REFS}">how the reference check works</a>.</td></tr>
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
        Page(REFS, "References", "Check a paper for hallucinated references before ARR",
             "What ACL Rolling Review counts as a citation problem, what deskcheck checks, and what a scan of "
             "3,232 references from 238 arXiv papers found.", ARR_CHECKED, REFERENCES,
             "How to check a paper for hallucinated references before ARR, ACL 2027 and ICML 2027"),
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
    heading = escape(page.h1 or page.title)
    desc = escape(page.description)
    related = "".join(f'<li><a href="{item.path}">{escape(item.title)}</a></li>'
                      for item in site if item.label and item != page)
    extra = illustration = ""
    if page.path == "index.html":
        data = {
            "@context": "https://schema.org", "@type": "SoftwareApplication",
            "name": "deskcheck", "description": page.description,
            "applicationCategory": "DeveloperApplication",
            "operatingSystem": "macOS, Linux, Windows", "softwareVersion": __version__,
            "offers": {"@type": "Offer", "price": 0, "priceCurrency": "USD"},
            "license": LICENSE, "url": page.url, "downloadUrl": PYPI,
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
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:image:alt" content="{IMAGE_ALT}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{IMAGE}">
<meta name="twitter:image:alt" content="{IMAGE_ALT}">
<link rel="stylesheet" href="site.css">
</head>
<body>
<header><nav aria-label="Documentation">{"".join(nav)}</nav></header>
<main>
{illustration}
<div class="date">Last checked against the official source: {page.checked}</div>
<h1>{heading}</h1>
{page.body}
{command}
<aside class="related"><h2>Related pages</h2><ul>{related}</ul></aside>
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
