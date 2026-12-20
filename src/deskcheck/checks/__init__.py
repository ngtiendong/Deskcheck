from . import anonymity, citations, hidden, pages, sections, style

ALL = {
    "style": style.run,
    "sections": sections.run,
    "pages": pages.run,
    "anonymity": anonymity.run,
    "hidden": hidden.run,
    "citations": citations.run,
}
