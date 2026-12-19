"""The policy wording and the claims manual, by section."""

import re

from fastapi import HTTPException

from backend.database import ROOT
from backend.models import DocumentName, Section

TITLES: dict[DocumentName, str] = {
    "policy_wording": "The policy wording",
    "claims_manual": "The claims manual",
}
# A topic opens a paragraph or a list item in bold, such as "**Wild animals.**".
TOPIC = re.compile(r"^(?:- )?\*\*(.+?)[.:]\*\*", re.MULTILINE)


def sections(document: DocumentName) -> list[Section]:
    """Return a document's numbered sections in order, starting with section 1."""
    text = (ROOT / "data" / f"{document}.md").read_text(encoding="utf-8")
    parts = [part.split("\n", 1) for part in re.split(r"^## ", text, flags=re.M)[1:]]
    return [Section(title=title, text=body.strip()) for title, body in parts]


def get_section(document: DocumentName, number: int) -> Section:
    """Return one section, or a 404 that says which sections there are."""
    found = sections(document)
    if not 1 <= number <= len(found):
        raise HTTPException(404, f"{TITLES[document]} has sections 1 to {len(found)}.")
    return found[number - 1]


def contents() -> str:
    """List the sections of both documents, with the topics inside each one.

    This goes after the claim agent's instructions, whatever their version.
    """
    lines = ["", "## Contents"]
    for document, title in TITLES.items():
        lines += ["", f"### {title}", ""]
        for section in sections(document):
            topics = TOPIC.findall(section.text)
            lines.append(section.title + (f": {'; '.join(topics)}" if topics else ""))
    return "\n".join(lines)
