"""What changed from one text to the next, with the changed words of a line marked."""

import re
from collections.abc import Iterator, Sequence
from difflib import SequenceMatcher
from typing import Literal

from backend.models import DiffLine, DiffPart

# How many lines to show on each side of a change.
CONTEXT = 2
# Two lines that share this much are one line that was edited.
ALIKE = 0.5


def words(line: str) -> list[str]:
    """Split a line into its words and the spaces between them."""
    return re.findall(r"\s+|\S+", line)


def likeness(old: str, new: str) -> float:
    """Say how much two lines share, from 0 to 1."""
    return SequenceMatcher(None, words(old), words(new), autojunk=False).ratio()


def whole(kind: Literal["same", "added", "removed", "gap"], text: str) -> DiffLine:
    """Make a line with no words marked."""
    return DiffLine(kind=kind, parts=[DiffPart(text=text, changed=False)])


def edited(old: str, new: str) -> Iterator[DiffLine]:
    """Show a line that was edited as it was and as it is, with its changes marked."""
    before, after = words(old), words(new)
    removed: list[DiffPart] = []
    added: list[DiffPart] = []
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        changed = tag != "equal"
        if i1 < i2:
            removed.append(DiffPart(text="".join(before[i1:i2]), changed=changed))
        if j1 < j2:
            added.append(DiffPart(text="".join(after[j1:j2]), changed=changed))
    yield DiffLine(kind="removed", parts=removed)
    yield DiffLine(kind="added", parts=added)


def replaced(old: Sequence[str], new: Sequence[str]) -> Iterator[DiffLine]:
    """Show the lines that took the place of others, each edited line as a pair."""
    place = 0
    for line in old:
        scores = [likeness(line, each) for each in new[place:]]
        if not scores or max(scores) < ALIKE:
            yield whole("removed", line)
            continue
        match = place + scores.index(max(scores))
        yield from (whole("added", each) for each in new[place:match])
        yield from edited(line, new[match])
        place = match + 1
    yield from (whole("added", each) for each in new[place:])


def diff(old: str, new: str) -> list[DiffLine]:
    """Return the lines that changed, with a few around them and the rest counted."""
    before, after = old.splitlines(), new.splitlines()
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    lines: list[DiffLine] = []
    shown = 0
    for group in matcher.get_grouped_opcodes(CONTEXT):
        lines += gap(group[0][1] - shown)
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                lines += [whole("same", line) for line in before[i1:i2]]
            else:
                lines += replaced(before[i1:i2], after[j1:j2])
        shown = group[-1][2]
    return lines + gap(len(before) - shown) if lines else []


def gap(count: int) -> list[DiffLine]:
    """Say how many unchanged lines are left out, if there are any."""
    if not count:
        return []
    return [whole("gap", f"{count} unchanged line{'s' if count > 1 else ''}")]
