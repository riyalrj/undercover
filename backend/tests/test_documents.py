import pytest

from backend.database import ROOT
from backend.documents import TITLES, sections


def get(client, document, number):
    return client.get(f"/api/documents/{document}/sections/{number}")


def test_one_section_and_no_more(client):
    section = get(client, "claims_manual", 9).json()
    assert section["title"] == "9. Repeat claims"
    assert section["text"].startswith("Before deciding any claim")
    assert section["text"].endswith("look harder at the later one.")
    assert "Meals without receipts" not in section["text"]


@pytest.mark.parametrize(
    ("document", "count"), [("policy_wording", 12), ("claims_manual", 14)]
)
def test_no_section_is_lost(client, document, count):
    text = (ROOT / "data" / f"{document}.md").read_text("utf-8")
    found = [get(client, document, number).json() for number in range(1, count + 1)]
    rebuilt = "\n\n".join(f"## {s['title']}\n\n{s['text']}" for s in found)
    assert rebuilt == text[text.index("## 1.") :].strip()
    for number, section in enumerate(found, start=1):
        assert section["title"].startswith(f"{number}. ")


def test_a_section_that_is_not_there(client):
    for number in (0, 99):
        response = get(client, "claims_manual", number)
        assert response.status_code == 404
        assert response.json()["detail"] == "The claims manual has sections 1 to 14."
    assert get(client, "decisions", 1).status_code == 422


def test_the_instructions_list_the_sections_without_their_text(client):
    instructions = client.get("/api/configuration").json()["instructions"]
    lines = instructions.splitlines()
    for document in TITLES:
        for section in sections(document):
            assert any(line.startswith(section.title) for line in lines)
            assert section.text not in instructions
    assert "Wild animals" in instructions
    assert "Monkeys" not in instructions
