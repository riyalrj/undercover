"""The comparison that the handlers read before they approve a change."""

from backend.diffs import diff

RULES = "\n".join(f"Rule {number} says this." for number in range(1, 11))


def shown(old, new):
    """Write each line with its kind, and its changed words in brackets."""
    return [
        (
            line.kind,
            "".join(f"[{p.text}]" if p.changed else p.text for p in line.parts),
        )
        for line in diff(old, new)
    ]


def test_texts_that_are_the_same_have_no_changes():
    assert diff(RULES, RULES) == []


def test_a_changed_word_is_marked_in_the_line_before_and_after():
    new = RULES.replace("Rule 5 says this.", "Rule 5 says that.")
    assert shown(RULES, new) == [
        ("gap", "2 unchanged lines"),
        ("same", "Rule 3 says this."),
        ("same", "Rule 4 says this."),
        ("removed", "Rule 5 says [this.]"),
        ("added", "Rule 5 says [that.]"),
        ("same", "Rule 6 says this."),
        ("same", "Rule 7 says this."),
        ("gap", "3 unchanged lines"),
    ]


def test_a_line_with_words_added_is_only_marked_where_they_are():
    old = "Decline when the wording rules it out."
    new = "Decline when the wording rules the whole claim out."
    assert shown(old, new) == [
        ("removed", "Decline when the wording rules [it] out."),
        ("added", "Decline when the wording rules [the whole claim] out."),
    ]


def test_a_new_line_beside_an_edited_one_is_only_added():
    old = "Read the claim.\nCheck the dates of the trip."
    new = "Read the claim.\nCount every bag.\nCheck the dates of the covered trip."
    assert shown(old, new) == [
        ("same", "Read the claim."),
        ("added", "Count every bag."),
        ("removed", "Check the dates of the trip."),
        ("added", "Check the dates of the [covered ]trip."),
    ]


def test_a_line_replaced_by_another_is_not_marked_word_by_word():
    assert shown("Refer it to a handler.", "Never pay twice!") == [
        ("removed", "Refer it to a handler."),
        ("added", "Never pay twice!"),
    ]


def test_lines_at_the_end():
    assert shown("One.", "One.\nTwo.") == [("same", "One."), ("added", "Two.")]
    assert shown("One.\nTwo.", "One.") == [("same", "One."), ("removed", "Two.")]


def test_one_unchanged_line_is_counted_as_one():
    old = "\n".join(["One.", "Two.", "Three.", "Four."])
    assert shown(old, old + "\nFive.")[0] == ("gap", "2 unchanged lines")
    assert shown(old[5:], old[5:] + "\nFive.")[0] == ("gap", "1 unchanged line")
