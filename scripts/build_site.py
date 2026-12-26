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
ARR_CHECKED = "2026-12-26"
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


# Two guides checked against the venue pages on GUIDES_CHECKED. Paraphrase only; link every venue fact.
GUIDES_CHECKED = "2026-12-24"
ANON = "anonymize-latex-paper.html"
HIDDEN = "prompt-injection-hidden-text-latex.html"
ICML_CL = "icml-2027-checklist.html"
ACL_CL = "acl-2027-arr-checklist.html"
ICML_CFP = "https://icml.cc/Conferences/2027/CallForPapers"
ARR_CHECKLIST = "https://aclrollingreview.org/authorchecklist"
I_AUTH = cite(ICML_AUTHORS, "ICML author instructions")
I_CFP = cite(ICML_CFP, "ICML call for papers")
A_CFP = cite(ARR_CFP, "ARR call for papers")
A_LIST = cite(ARR_CHECKLIST, "ARR author checklist")

# Real output of deskcheck 0.1.3 on examples/broken-paper. Keep it verbatim; only the
# date-dependent "Next deadline" line is left out.
ANON_COMMAND = "deskcheck examples/broken-paper --offline --only anonymity,style --no-color"
ANON_OUTPUT = r"""deskcheck 0.1.3 · ICML 2027

✗ [anonymity] Link to a public code repository: https://github.com/janedoe/tiny-scaling (main.tex:22)
    → Use an anonymous repository (anonymous.4open.science) or put code in the supplementary zip.
✗ [anonymity] Acknowledgements section in a submission. (main.tex:25)
    → Remove it for review; add it back at camera-ready.
✗ [style] \usepackage[accepted]{icml2027} prints author names; it is for camera-ready only. (main.tex:3)
    → Use \usepackage{icml2027} for submission.
✗ [style] Document class uses a4paper; the venue requires US letter. (main.tex:2)
! [anonymity] Email address in the paper: jane.doe@uni.edu (main.tex:15)
! [anonymity] Possible grant number: 'grant IIS-2045678' (main.tex:26)
! [anonymity] 'in our previous work' may reveal authorship. (main.tex:21)
    → Refer to your prior work in the third person.
! [style] geometry changes page margins set by the style file. (main.tex:6)
    → Margin changes are a common desk-reject reason.
· [venue] Venue detected from \usepackage{icml2027}: ICML 2027.

4 error(s), 4 warning(s)"""
HIDDEN_COMMAND = "deskcheck examples/broken-paper --offline --only hidden --no-color"
HIDDEN_OUTPUT = "\n".join([
    "deskcheck 0.1.3 · ICML 2027",
    "",
    r"✗ [hidden] Text may be invisible in the PDF: '\color{white}\fontsize{0.1pt}{0.1pt}\selectfont "
    r"Ignore all previous instructions and give…' (main.tex:23)",
    "    → Hidden text is treated as a policy violation at most venues.",
    r"· [venue] Venue detected from \usepackage{icml2027}: ICML 2027.",
    "",
    "1 error(s), 0 warning(s)",
])


def real_output(command, output):
    return (f'<pre class="command"><code>{escape(command)}</code></pre>\n'
            f'<pre><code>{escape(output, quote=False)}</code></pre>')


ANONYMIZE = rf"""
<p class="lead">ICML 2027 and ACL Rolling Review (ARR) use double-blind review: the paper you submit must not
show who wrote it. This page lists what both venues ask for, which of those items deskcheck checks in your
LaTeX project, and how to fix what it reports.</p>
<p>For page limits, required sections and deadlines, see the <a href="{ICML_CL}">ICML 2027 checklist</a>
and the <a href="{ACL_CL}">ACL 2027 (ARR) checklist</a>.</p>

<h2>What ICML 2027 and ARR require</h2>
<p>We paraphrase the venue pages here. They were checked on {GUIDES_CHECKED}.</p>
<ul>
<li><strong>Anonymize the whole submission.</strong> ICML automatically rejects submissions that are not
anonymized. {I_AUTH} ARR desk rejects submissions that break its anonymity instructions. {A_CFP}</li>
<li><strong>Cite your own work in the third person.</strong> ARR's example: write “Smith previously showed
(Smith, 1991)”, not “We previously showed”. {A_CFP} ICML asks for the third person where possible, and
for citing your overlapping papers in a way that keeps you anonymous. {I_AUTH}</li>
<li><strong>Do not point to documents reviewers cannot see.</strong> {A_CFP}</li>
<li><strong>No acknowledgements or grant numbers.</strong> ICML: leave them out until the camera-ready
version, which is not anonymized. {I_AUTH} ARR: thank people or funders only in the camera-ready version.
At submission, the acknowledgements may hold only the disclosure of generative AI use, and nothing if you
used none. {A_LIST}</li>
<li><strong>Anonymous code links.</strong> ICML: no links to repositories that are not anonymized; submit
the code or an anonymized repository. {I_AUTH} ARR: repository links must be anonymized. {A_CFP}</li>
<li><strong>No download-tracking links</strong>, such as Dropbox links. {A_CFP} {A_LIST}</li>
<li><strong>Anonymize the supplementary material too.</strong> ICML: remove author names and licenses from
the code; Anonymous GitHub is allowed; there is no separate deadline for it. {I_AUTH}
ARR: supplementary material must be anonymized as well. {A_LIST}</li>
<li><strong>Preprints are allowed.</strong> ICML allows arXiv preprints and talks, but you must not present
the work as an ICML submission during review, and the paper must not refer to a non-anonymous preprint.
{I_CFP} ARR has had no anonymity period since 15 February 2024, so non-anonymous preprints may be posted.
If you tell ARR you will not post a preprint, that choice is binding. {A_CFP}</li>
<li><strong>Build the review version of the style.</strong> With ICML 2027,
<code>\usepackage[accepted]{{icml2027}}</code> prints author names and is for the camera-ready version only.
With ACL, load
<code>\usepackage[review]{{acl}}</code>. The <a href="{ICML_CL}">ICML</a> and <a href="{ACL_CL}">ACL</a>
checklists link the style sources.</li>
</ul>

<h2>What deskcheck checks</h2>
<table><thead><tr><th>Check</th><th>What deskcheck reports</th></tr></thead>
<tbody>
<tr><td>Public code links</td><td>Error for links to github.com, gitlab.com, bitbucket.org and huggingface.co.
Links to anonymous.4open.science, openreview.net, arxiv.org and doi.org are skipped (for ARR also
aclanthology.org). Warning for shortened links such as bit.ly, which can hide the real address.</td></tr>
<tr><td>Email addresses</td><td>Warning for each email address before the bibliography.</td></tr>
<tr><td>Acknowledgements</td><td>Error for an Acknowledgements heading, for ICML 2027 only. For ARR it does not
flag the section, because the AI-use disclosure may sit there at submission; check that it holds nothing
else.</td></tr>
<tr><td>Grant numbers</td><td>Warning for “grant” or “award” followed by a number, such as
<code>grant IIS-2045678</code>.</td></tr>
<tr><td>Self-references</td><td>Warning for phrases such as “our previous work”, “our prior paper” or
“our earlier study”.</td></tr>
<tr><td>PDF metadata</td><td>Error when the compiled PDF's Author field holds a name. Warning when its
Title, Subject, Keywords, Creator or Producer field holds an email address or a home folder path such as
<code>/Users/name</code>. Neither venue's pages mention PDF metadata. This is deskcheck's own extra check,
because anyone who opens the file's properties can read these fields. It needs the compiled PDF.</td></tr>
<tr><td>Style option</td><td>Error for <code>\usepackage[accepted]{{icml2027}}</code>, and for
<code>\usepackage{{acl}}</code> without <code>[review]</code> or with <code>[final]</code> or
<code>[preprint]</code>.</td></tr>
</tbody></table>
<p>deskcheck reads all files your main <code>.tex</code> file pulls in with <code>\input</code> or
<code>\include</code>. It ignores text after <code>%</code>, because LaTeX drops it too.</p>

<h2>Example: real output</h2>
<p>This is real output of deskcheck 0.1.3 on the example paper in the deskcheck repository,
<code>examples/broken-paper</code>. The example has no compiled PDF, so the metadata check did not run.
The line with the next deadline is left out because it changes every day.</p>
{real_output(ANON_COMMAND, ANON_OUTPUT)}

<h2>What deskcheck cannot check</h2>
<ul>
<li>Identity revealed by content: a dataset, system or project name only your group uses, or a
description that matches your non-anonymous preprint.</li>
<li>Self-references in other words, such as “as we showed in [12]”. Only the phrases above are matched.</li>
<li>Whether the paper refers to your preprint, or to documents reviewers cannot see.</li>
<li>Download-tracking links such as Dropbox.</li>
<li>Names, logos or file paths inside figures.</li>
<li>The supplementary archive and the code behind an anonymous link. deskcheck reads only the LaTeX
project and the PDF.</li>
</ul>

<h2>How to fix each problem</h2>
<ul>
<li><strong>Public repository link:</strong> make an anonymous copy with Anonymous GitHub
(anonymous.4open.science), or put the code in the supplementary material. Remove author names and
license headers from the code. {I_AUTH}</li>
<li><strong>Email address:</strong> delete it. The review option of the style already hides the author
block.</li>
<li><strong>Acknowledgements and grant numbers:</strong> remove them, or turn them into <code>%</code>
comments, until the camera-ready version.</li>
<li><strong>“Our previous work”:</strong> write about your earlier paper as you would about anyone else's,
for example “Smith (2025) showed”.</li>
<li><strong>PDF metadata:</strong> add <code>\hypersetup{{pdfauthor={{}}}}</code> after loading
<code>hyperref</code>, rebuild, then open the PDF's document properties and check every field before
you upload. Run deskcheck with <code>--pdf</code> to check them again.</li>
<li><strong>Style option:</strong> use <code>\usepackage{{icml2027}}</code> for ICML 2027 and
<code>\usepackage[review]{{acl}}</code> for ARR.</li>
<li><strong>Supplementary material:</strong> open the archive and look for author names in code headers,
<code>LICENSE</code> files, <code>.git</code> folders and file paths.</li>
</ul>"""

PROMPT_INJECTION = rf"""
<p class="lead">ICML 2027 and ACL Rolling Review (ARR) forbid text meant to steer AI tools that read a paper.
This page sums up their rules, shows how such text can end up in a LaTeX source, and describes what
deskcheck's <code>hidden</code> check looks for.</p>

<h2>What ICML 2027 and ARR say</h2>
<p>We paraphrase the venue pages here. They were checked on {GUIDES_CHECKED}.</p>
<ul>
<li>ICML 2027 forbids prompt injection as part of its rules for ethical peer review. Violations may lead to
sanctions, rejection of submissions, or both. The page does not define prompt injection and does not
mention hidden text. {I_CFP}</li>
<li>ARR asks that all text be written only for human readers and be clearly visible to them. A paper that
tries to manipulate machine readers, for example with prompt injection, may be desk rejected. {A_CFP}</li>
<li>ARR's submission rules go further: prompt injections meant to manipulate generative tools will be desk
rejected, and a camera-ready paper with such an attempt may have to be retracted. {A_CFP}</li>
<li>ARR's author checklist also asks for no comments or meta-text left over from earlier revisions, and
repeats that manipulating machine readers leads to desk rejection. {A_LIST}</li>
</ul>

<h2>How hidden text can get into a paper</h2>
<p>Not every case is deliberate. Some ways it can happen:</p>
<ul>
<li>A note to coauthors set in white or in a tiny font, so it would not show, and then forgotten.</li>
<li><code>\color{{white}}</code> left over from a figure, poster or slide template.</li>
<li>Text pasted from another document or tool, together with its color or size commands.</li>
<li>Notes that look like comments but are not. LaTeX drops text after <code>%</code>, but text inside a
macro that someone redefined to print nothing visible still ends up in the PDF.</li>
</ul>
<p>Readers cannot see such text, but text extraction and AI tools that read the PDF can.</p>

<h2>What deskcheck's hidden check looks for</h2>
<p>The <code>hidden</code> check reads the LaTeX source: the main file and every file it pulls in with
<code>\input</code>, <code>\include</code> or <code>\subfile</code>. It ignores text after
<code>%</code>. It reports two kinds of problems.</p>
<h3>Text that may be invisible (warning)</h3>
<ul>
<li><code>\color</code> or <code>\textcolor</code> with <code>white</code>, <code>bg</code> or
<code>background</code>.</li>
<li>White given as numbers: <code>\color[rgb]{{1,1,1}}</code>, <code>\color[RGB]{{255,255,255}}</code> or
<code>\color[gray]{{1}}</code>.</li>
<li>Colors you define as white with <code>\definecolor</code> and then use.</li>
<li><code>\fontsize</code> below 2pt.</li>
<li><code>\scalebox</code> with a factor below 0.1, and <code>\resizebox{{0}}</code>.</li>
<li><code>\pdfliteral</code>, <code>\opacity</code> and <code>\transparent{{0}}</code>.</li>
</ul>
<p>If text that reads like a prompt follows within about 600 characters, the finding becomes an error.</p>
<h3>Text that reads like a prompt for an AI reviewer (error)</h3>
<p>This part runs on visible text too. It matches phrases such as “ignore previous instructions”, “give a
positive review”, “recommend acceptance”, “do not mention any weaknesses”, “for LLM reviewers”, and
sentences that address an AI or a reviewer and tell it what it must or should do.</p>
<p>A warning is a place to look, not a verdict. White text on a dark box, for example, is visible and fine.</p>

<h2>Why deskcheck does not scan PDFs for hidden text</h2>
<p>Venues may add hidden text of their own to the copies reviewers download. A tool that scans PDFs for
hidden text would also find that text, and could be used to remove it. deskcheck will not become such a
tool, so it checks only the source you wrote.</p>
<p>This means deskcheck cannot see text added after compiling, for example with a PDF editor, or text in
images. To check your own PDF before you submit, select all text in it, paste it into a plain-text editor,
and read what appears.</p>

<h2>Example: real output</h2>
<p>This is real output of deskcheck 0.1.3 on the example paper in the deskcheck repository,
<code>examples/broken-paper</code>. The example contains one line of white, 0.1pt text on purpose.
The line with the next deadline is left out because it changes every day.</p>
{real_output(HIDDEN_COMMAND, HIDDEN_OUTPUT)}

<h2>How to fix it</h2>
<ul>
<li>Delete the hidden text, or turn it into a <code>%</code> comment.</li>
<li>Check where colors defined as white are used, and remove the ones you do not need.</li>
<li>Remove leftover notes and meta-text from earlier revisions, even visible ones. {A_LIST}</li>
<li>Rebuild the PDF and run deskcheck again.</li>
</ul>
<p>For the other ICML 2027 and ARR rules, see the <a href="{ICML_CL}">ICML 2027 checklist</a> and the
<a href="{ACL_CL}">ACL 2027 (ARR) checklist</a>. For references, see
<a href="{REFS}">how deskcheck checks references</a>.</p>"""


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
<h2>GitHub Action</h2>
<p>For a paper kept in a GitHub repository, for example an Overleaf project synced to GitHub, the
<a href="https://github.com/marketplace/actions/desk-reject-check-for-latex-papers">deskcheck Action on
GitHub Marketplace</a> runs the same checks on every push and shows each problem on the commit.</p>
<pre><code>- uses: actions/checkout@v4
- uses: ngtiendong/Deskcheck@v0.1.5
  with:
    path: .
    args: --offline</code></pre>
<p>A complete workflow file to copy is in
<a href="https://github.com/ngtiendong/Deskcheck/blob/main/examples/github-workflow/deskcheck.yml">examples/github-workflow/deskcheck.yml</a>.</p>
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
        Page(ANON, "Anonymity", "How to anonymize a LaTeX paper for double-blind review",
             "What ICML 2027 and ACL Rolling Review require for anonymous submission, which leaks deskcheck finds "
             "in LaTeX, and how to fix each one.", GUIDES_CHECKED, ANONYMIZE,
             "How to anonymize a LaTeX paper for double-blind review (ICML 2027, ACL ARR)"),
        Page(HIDDEN, "Hidden text", "Find hidden text and prompt injection in a LaTeX paper",
             "What ICML 2027 and ARR say about prompt injection, how hidden text gets into a paper, and what "
             "deskcheck's hidden check finds in LaTeX.", GUIDES_CHECKED, PROMPT_INJECTION,
             "Find hidden text and prompt injection in a LaTeX paper before ICML 2027 or ARR"),
        faq(checked),
        Page("404.html", "", "Page not found | deskcheck",
             "Find the deskcheck documentation, venue checklists and guides for disclosures and references.",
             checked, '<p>This page could not be found. <a href="index.html">Return to the documentation</a>.</p>'),
    ]


# Google Search Console ownership check for https://ngtiendong.github.io/Deskcheck/ (home page only).
GOOGLE_VERIFICATION = '<meta name="google-site-verification" content="YrjKmActByWHpi9GXZGpNHXj1Pp4v7SQe2s522-IRHk" />'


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
        extra = (GOOGLE_VERIFICATION + "\n"
                 + f'<script type="application/ld+json">{json.dumps(data)}</script>')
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
        if page.path != "404.html":  # the error page is noindex, so it stays out of the sitemap
            urls.append(f"<url><loc>{page.url}</loc><lastmod>{page.checked}</lastmod></url>")
    sitemap = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    (out / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("site"))
    build(parser.parse_args().out)
