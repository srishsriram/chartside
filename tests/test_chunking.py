from ingestion.chunking import (
    chunk_guideline,
    chunk_note,
    leading_date,
    split_sections,
    word_windows,
)

NOTE = """
2021-03-14

# Chief Complaint
No complaints.

# Allergies

# Assessment and Plan
Patient is presenting with acute bronchitis (disorder).

## Plan
The patient was prescribed the following medications:
- acetaminophen 325 mg oral tablet
"""


def test_split_on_top_level_headers_keeps_plan_with_assessment() -> None:
    sections = split_sections(NOTE)
    assert [title for title, _ in sections] == ["Chief Complaint", "Assessment and Plan"]
    assert "## Plan" in sections[1][1] and "acetaminophen" in sections[1][1]


def test_empty_sections_are_skipped() -> None:
    assert all(title != "Allergies" for title, _ in split_sections(NOTE))


def test_leading_date() -> None:
    assert leading_date(NOTE) == "2021-03-14"
    assert leading_date("# no date") is None


def test_word_windows_cap_and_overlap() -> None:
    text = " ".join(str(i) for i in range(25))
    windows = word_windows(text, max_words=10, overlap=3)
    assert all(len(w.split()) <= 10 for w in windows)
    assert windows[0].split()[-3:] == windows[1].split()[:3]
    assert windows[-1].split()[-1] == "24"


def test_short_text_is_one_window() -> None:
    assert word_windows("a b c", max_words=10, overlap=3) == ["a b c"]


def test_chunk_ids_headers_and_metadata() -> None:
    chunks = chunk_note("note-1", "2021-03-14", NOTE)
    assert [c.id for c in chunks] == ["note-1:0", "note-1:1"]
    assert chunks[1].text.startswith("[2021-03-14 | Assessment and Plan]\n")
    assert chunks[1].metadata["section"] == "Assessment and Plan"
    assert all(c.source_ref == "note-1" for c in chunks)


def test_guideline_chunks_carry_title_section_and_source() -> None:
    text = (
        "<!-- source: https://example.gov/rec | retrieved: 2026-12-14 | public domain -->\n"
        "title: Hypertension in Adults: Screening\n\n"
        "# Recommendation Summary\n\nScreen adults for hypertension. Grade: A\n\n"
        "# Screening Intervals\n\nEvery year in adults 40 years or older.\n"
    )
    chunks = chunk_guideline("uspstf-hypertension-screening", text)
    assert [c.id for c in chunks] == [
        "guideline:uspstf-hypertension-screening:0",
        "guideline:uspstf-hypertension-screening:1",
    ]
    assert chunks[1].text == (
        "[Hypertension in Adults: Screening | Screening Intervals]\n"
        "Every year in adults 40 years or older."
    )
    assert chunks[0].metadata["source_url"] == "https://example.gov/rec"
