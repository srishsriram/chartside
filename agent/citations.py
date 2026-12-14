"""Citation check: every cited id must have come from a tool in this turn.

Citations are written in square brackets after a claim: [<id>] or [<id>, <id>].
Ids are FHIR resource ids (UUID-like), note chunk ids (<uuid>:<n>) or guideline
chunk ids (guideline:<slug>:<n>).
"""

import re
from dataclasses import dataclass

BRACKETS = re.compile(r"\[([^\[\]]+)\]")
ID_SHAPE = re.compile(
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?::\d+)?"
    r"|guideline:[a-z0-9-]+:\d+)$"
)
ID_PREFIX = re.compile(r"^(?:id|ref|source)\s*[:=]\s*", re.IGNORECASE)


@dataclass(frozen=True)
class CitationCheck:
    cited: list[str]
    invalid: list[str]
    verified: bool
    reason: str


def cited_ids(answer: str) -> list[str]:
    """Ids cited in the answer, in order, without duplicates."""
    found: list[str] = []
    for group in BRACKETS.findall(answer):
        for token in re.split(r"[,;\s]+", group.strip()):
            candidate = ID_PREFIX.sub("", token.strip().strip("`'\"")).lower()
            if ID_SHAPE.match(candidate) and candidate not in found:
                found.append(candidate)
    return found


def check_citations(answer: str, returned_ids: set[str], tools_called: int) -> CitationCheck:
    """Verified: no invented ids, and at least one citation whenever a tool returned
    something citable. An answer from tools that returned nothing citable (an empty
    search, or a score from inputs given in the question) needs no citation. An
    answer with no tool call at all is never verified: nothing grounds it, and a
    hand check found one claiming a search it never ran."""
    returned = {i.lower() for i in returned_ids}
    cited = cited_ids(answer)
    invalid = [i for i in cited if i not in returned]
    if invalid:
        return CitationCheck(cited, invalid, False, "cites ids no tool returned in this turn")
    if tools_called == 0:
        return CitationCheck(cited, invalid, False, "no tool was called in this turn")
    if returned and not cited:
        return CitationCheck(cited, invalid, False, "tool results were used but nothing is cited")
    return CitationCheck(cited, invalid, True, "ok")
