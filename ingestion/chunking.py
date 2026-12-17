"""Section-aware chunking of clinical notes.

Synthea notes are markdown-like: a date line, then top-level `# Section` headers.
`## Plan` stays inside "Assessment and Plan" so a diagnosis and what was done
about it land in the same chunk. Long sections are split into overlapping word
windows. Every chunk starts with a `[date | section]` header so it carries its
own context. These are the defaults; other sizes were tried in evals/retrieval_experiments.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_WORDS = 200
OVERLAP_WORDS = 40

_SECTION_HEADER = re.compile(r"^# (.+?)\s*$", re.MULTILINE)
_LEADING_DATE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})")


@dataclass(frozen=True)
class Chunk:
    id: str
    source_ref: str
    text: str
    metadata: dict[str, str | int] = field(default_factory=lambda: {})


def leading_date(text: str) -> str | None:
    """The YYYY-MM-DD date Synthea puts on a note's first line, if present."""
    match = _LEADING_DATE.match(text)
    return match.group(1) if match else None


def split_sections(text: str) -> list[tuple[str, str]]:
    """[(section title, body)] for each top-level header with a non-empty body."""
    headers = list(_SECTION_HEADER.finditer(text))
    sections: list[tuple[str, str]] = []
    for i, header in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[header.end():end].strip()
        if body:
            sections.append((header.group(1).strip(), body))
    return sections


def word_windows(text: str, max_words: int, overlap: int) -> list[str]:
    """Split text into windows of at most max_words, each overlapping the last by `overlap`."""
    if overlap >= max_words:
        raise ValueError("overlap must be smaller than max_words")
    words = text.split()
    if len(words) <= max_words:
        return [" ".join(words)]
    step = max_words - overlap
    windows: list[str] = []
    for start in range(0, len(words), step):
        windows.append(" ".join(words[start:start + max_words]))
        if start + max_words >= len(words):
            break
    return windows


def chunk_note(
    note_id: str,
    note_date: str,
    text: str,
    max_words: int = MAX_WORDS,
    overlap: int = OVERLAP_WORDS,
) -> list[Chunk]:
    """Chunks for one note. Ids are `<note_id>:<n>`, stable for fixed chunk settings."""
    chunks: list[Chunk] = []
    for section, body in split_sections(text):
        for window in word_windows(body, max_words, overlap):
            n = len(chunks)
            chunks.append(Chunk(
                id=f"{note_id}:{n}",
                source_ref=note_id,
                text=f"[{note_date} | {section}]\n{window}",
                metadata={"section": section, "note_date": note_date, "chunk_index": n},
            ))
    return chunks


_GUIDELINE_SOURCE = re.compile(r"^<!-- source: (\S+)")
_GUIDELINE_TITLE = re.compile(r"^title: (.+?)\s*$", re.MULTILINE)


def chunk_guideline(
    slug: str,
    text: str,
    max_words: int = MAX_WORDS,
    overlap: int = OVERLAP_WORDS,
) -> list[Chunk]:
    """Chunks for one guideline file from data/guidelines/ (see data/fetch_guidelines.py).

    Ids are `guideline:<slug>:<n>`. Each chunk starts with `[title | section]`.
    """
    title_match = _GUIDELINE_TITLE.search(text)
    source_match = _GUIDELINE_SOURCE.match(text)
    title = title_match.group(1) if title_match else slug
    source_url = source_match.group(1) if source_match else ""
    chunks: list[Chunk] = []
    for section, body in split_sections(text):
        for window in word_windows(body, max_words, overlap):
            n = len(chunks)
            chunks.append(Chunk(
                id=f"guideline:{slug}:{n}",
                source_ref=slug,
                text=f"[{title} | {section}]\n{window}",
                metadata={"title": title, "section": section, "source_url": source_url,
                          "chunk_index": n},
            ))
    return chunks
