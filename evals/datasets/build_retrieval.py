"""Build the two retrieval question sets: 100 patient-scoped questions in lay wording
(retrieval.jsonl) and the same 100 in clinical wording (retrieval_clinical.jsonl).

How questions avoid copying the answer text:
1. A question comes from the structured data behind a visit (a Condition,
   MedicationRequest or Procedure linked to the visit's Encounter), never from the
   note's text, and is phrased with the lay wording in synonyms.py.
2. Relevance is defined from structured data: every note of that patient whose
   encounter carries the concept, restricted to the Assessment and Plan section,
   where the concept is actually mentioned. Relevance is stored as note ids +
   section + mention patterns rather than chunk ids, so it survives changes to
   chunk size.
3. Overlap check: the question shares no word with the concept's coded wording,
   and at most MAX_SECTION_OVERLAP content words with any relevant section.

The clinical set swaps the lay wording for the coded term the relevant notes use
("acute bronchitis"), which is how the agent phrases its searches. It shares words
with the notes by design, so it favours keyword search as much as the lay set
penalises it. When a lay wording covers several drugs, the question names one of them
and only notes mentioning that one are relevant.

Run:  uv run python -m evals.datasets.build_retrieval
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.datasets.synonyms import CONCEPTS, Concept
from ingestion.chunking import split_sections
from ingestion.fhir import first_coding, medication_concept, note_text, ref_id, resources_by_type

ROOT = Path(__file__).resolve().parents[2]
RAW_FHIR_DIR = ROOT / "data" / "raw" / "fhir"
OUT = Path(__file__).resolve().parent / "retrieval.jsonl"
CLINICAL_OUT = OUT.with_name("retrieval_clinical.jsonl")

SEED = 20261213
TARGET_QUESTIONS = 100
PER_PATIENT = 2
SECTION = "Assessment and Plan"
MAX_SECTION_OVERLAP = 2
MAX_PER_CONCEPT = 5

TEMPLATES: dict[str, list[str]] = {
    "condition": [
        "Find the visit where this patient was diagnosed with {lay}.",
        "When was this patient seen for {lay}?",
        "Which note covers the episode of {lay}?",
    ],
    "medication": [
        "Find the visit where this patient was started on {lay}.",
        "Which visit put this patient on {lay}?",
        "When did this patient receive a new order for {lay}?",
    ],
    "procedure": [
        "Find the visit where this patient had {lay}.",
        "Which note records {lay} for this patient?",
        "When did this patient undergo {lay}?",
    ],
}

STOPWORDS = {
    "a",
    "an",
    "the",
    "of",
    "for",
    "on",
    "in",
    "at",
    "to",
    "by",
    "with",
    "and",
    "or",
    "was",
    "were",
    "is",
    "did",
    "had",
    "this",
    "that",
    "which",
    "when",
    "where",
    "what",
    "who",
    "into",
    "up",
    "new",
    "find",
    "patient",
    "visit",
    "note",
    "notes",
}
WORD = re.compile(r"[a-z0-9]+")


def content_words(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if w not in STOPWORDS}


@dataclass
class Note:
    id: str
    encounter_id: str
    section_text: str  # lowercase Assessment and Plan section, "" if absent


def notes_by_encounter(by_type: dict[str, list[dict[str, Any]]]) -> dict[str, Note]:
    out: dict[str, Note] = {}
    for doc in by_type["DocumentReference"]:
        encounter_id = ref_id(doc["context"]["encounter"][0]["reference"]) or ""
        sections = dict(split_sections(note_text(doc)))
        out[encounter_id] = Note(doc["id"], encounter_id, sections.get(SECTION, "").lower())
    return out


def coded_items(by_type: dict[str, list[dict[str, Any]]]) -> list[tuple[str, str, str]]:
    """(kind, lowercase display, encounter id) for conditions, medications and procedures."""
    medications = {m["id"]: m for m in by_type["Medication"]}
    items: list[tuple[str, str, str]] = []
    for kind, rtype in (("condition", "Condition"), ("procedure", "Procedure")):
        for r in by_type[rtype]:
            display = (first_coding(r.get("code")).get("display") or "").lower()
            items.append((kind, display, ref_id(r.get("encounter", {}).get("reference")) or ""))
    for r in by_type["MedicationRequest"]:
        display = (medication_concept(r, medications).get("display") or "").lower()
        items.append(("medication", display, ref_id(r.get("encounter", {}).get("reference")) or ""))
    return items


def relevant_notes(
    concept: Concept, items: list[tuple[str, str, str]], notes: dict[str, Note]
) -> list[Note]:
    """Notes whose encounter carries the concept and whose A&P section mentions it."""
    encounters = {
        enc
        for kind, display, enc in items
        if kind == concept.kind and any(p in display for p in concept.patterns)
    }
    return [
        notes[enc]
        for enc in sorted(encounters)
        if enc in notes and any(p in notes[enc].section_text for p in concept.patterns)
    ]


def overlap(question: str, concept: Concept, notes: list[Note]) -> int | None:
    """Max content-word overlap with any relevant section, or None if the question
    shares a word with the coded wording."""
    q = content_words(question)
    if q & content_words(" ".join(concept.patterns)):
        return None
    return max(len(q & content_words(n.section_text)) for n in notes)


def questions_for_patient(
    path: Path, rng: random.Random, rejects: Counter[str]
) -> list[dict[str, Any]]:
    by_type = resources_by_type(json.loads(path.read_text(encoding="utf-8")))
    patient_id = by_type["Patient"][0]["id"]
    notes = notes_by_encounter(by_type)
    items = coded_items(by_type)
    candidates = [(c, n) for c in CONCEPTS if (n := relevant_notes(c, items, notes))]
    rng.shuffle(candidates)
    picked: list[dict[str, Any]] = []
    tried: set[Concept] = set()
    kinds_used: set[str] = set()
    # First pass: at most one concept per kind. Second pass: anything left.
    for allow_repeat_kind in (False, True):
        for concept, rel in candidates:
            if len(picked) == PER_PATIENT:
                return picked
            if concept in tried or (concept.kind in kinds_used and not allow_repeat_kind):
                continue
            tried.add(concept)
            question = rng.choice(TEMPLATES[concept.kind]).format(lay=concept.lay)
            n_overlap = overlap(question, concept, rel)
            if n_overlap is None:
                rejects["shares coded wording"] += 1
                continue
            if n_overlap > MAX_SECTION_OVERLAP:
                rejects["section overlap > 2"] += 1
                continue
            kinds_used.add(concept.kind)
            picked.append(question_row(patient_id, question, concept, rel, n_overlap))
    return picked


def question_row(
    patient_id: str, question: str, concept: Concept, rel: list[Note], n_overlap: int
) -> dict[str, Any]:
    return {
        "patient_id": patient_id,
        "question": question,
        "kind": concept.kind,
        "lay": concept.lay,
        "relevant": {
            "note_ids": [n.id for n in rel],
            "section": SECTION,
            "mention_patterns": list(concept.patterns),
        },
        "section_overlap_words": n_overlap,
    }


def capped_sample(pool: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    """Up to TARGET_QUESTIONS rows, at most MAX_PER_CONCEPT per concept, so one frequent
    concept (medication reconciliation is done at almost every visit) can't dominate."""
    shuffled = rng.sample(pool, len(pool))
    per_concept: Counter[str] = Counter()
    picked: list[dict[str, Any]] = []
    for row in shuffled:
        if len(picked) == TARGET_QUESTIONS:
            break
        if per_concept[row["lay"]] < MAX_PER_CONCEPT:
            per_concept[row["lay"]] += 1
            picked.append(row)
    return picked


def all_section_texts() -> dict[str, str]:
    """Note id -> lowercase Assessment and Plan section, for every patient."""
    texts: dict[str, str] = {}
    for path in sorted(RAW_FHIR_DIR.glob("*.json")):
        by_type = resources_by_type(json.loads(path.read_text(encoding="utf-8")))
        texts |= {note.id: note.section_text for note in notes_by_encounter(by_type).values()}
    return texts


def clinical_row(row: dict[str, Any], texts: dict[str, str]) -> dict[str, Any]:
    """The same question with the lay wording replaced by the term most of its notes use."""
    relevant = row["relevant"]
    by_term = {
        term: [n for n in relevant["note_ids"] if term in texts[n]]
        for term in relevant["mention_patterns"]
    }
    term = max(by_term, key=lambda t: len(by_term[t]))
    return {
        **row,
        "question": row["question"].replace(row["lay"], term),
        "relevant": {**relevant, "note_ids": by_term[term], "mention_patterns": [term]},
    }


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    rng = random.Random(SEED)
    rejects: Counter[str] = Counter()
    pool: list[dict[str, Any]] = []
    for path in sorted(RAW_FHIR_DIR.glob("*.json")):
        pool.extend(questions_for_patient(path, rng, rejects))
    rows = sorted(capped_sample(pool, rng), key=lambda r: (r["patient_id"], r["question"]))
    for i, row in enumerate(rows):
        row["id"] = f"ret-{i:03d}"
    write_rows(OUT, rows)
    texts = all_section_texts()
    write_rows(CLINICAL_OUT, [clinical_row(row, texts) for row in rows])
    kinds = Counter(r["kind"] for r in rows)
    overlaps = Counter(r["section_overlap_words"] for r in rows)
    print(f"pool {len(pool)} -> wrote {len(rows)} questions to {OUT}")
    print(f"patients covered: {len({r['patient_id'] for r in rows})}  kinds: {dict(kinds)}")
    print(f"section overlap words: {dict(sorted(overlaps.items()))}  rejected: {dict(rejects)}")


if __name__ == "__main__":
    main()
