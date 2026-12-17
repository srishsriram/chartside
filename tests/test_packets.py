"""The fax packet builder, on a tiny made-up case. No download is needed."""

from dataclasses import replace

import pytest
from PIL import Image, ImageDraw

from evals.packets.build import build, ink, problems
from evals.packets.case import Damage, Decoy, Document, Finding, Packet
from evals.packets.fax import fax, move_box
from evals.packets.fetch import verify
from evals.packets.render import HEIGHT, WIDTH, page_text, render

LABS = """
# Test Lab
| Test | Result |
| Creatinine | {{crea:1.9}} |
"""
TINY = Packet(
    id="tiny",
    split="dev",
    patient="Pat Example",
    birth_date="1950-01-01",
    reason="test",
    fax_line="TEST",
    documents=(
        Document("lab_report", (LABS,), damage="bad"),
        Document("lab_report", (LABS,), duplicate=True),
        Document("note", ("Dose raised {{dose:on purpose}}.",), damage="clean"),
        Document("note", ("Nobody can read this.",), damage="unreadable", whole_page="smear"),
    ),
    findings=(
        Finding("crea", "trend", "Creatinine is 1.9."),
        Finding("smear", "unreadable_page", "Page 4 can't be read."),
    ),
    decoys=(Decoy("dose", "The dose changed.", "On purpose."),),
)


def test_markup_is_dropped_from_the_page_text() -> None:
    assert page_text(LABS) == "Test Lab\nTest\tResult\nCreatinine\t1.9"
    assert page_text("**Name:** {{a:Pat}}\n~ signed") == "Name: Pat\nsigned"


def test_long_lines_run_on_but_lists_and_labels_do_not() -> None:
    long = "word " * 20 + "end"
    assert page_text(f"{long}\nnext") == f"{long} next"
    assert page_text(f"{long}\n2. next") == f"{long}\n2. next"
    assert page_text(f"{long}\n**Label:** next") == f"{long}\nLabel: next"


def test_evidence_that_wraps_has_one_box_per_line() -> None:
    page = render("{{a:" + "evidence " * 25 + "end}}")
    assert len(page.marks) == 1
    assert len(page.marks[0].boxes) > 1
    assert all(ink(page.image, box) > 0.02 for box in page.marks[0].boxes)


def test_text_that_does_not_fit_is_an_error() -> None:
    with pytest.raises(ValueError, match="overflows"):
        render("line\n" * 200)


@pytest.mark.parametrize("degrees", [-2.5, 0.0, 2.5])
def test_boxes_follow_a_turned_page(degrees: float) -> None:
    box = (1200, 300, 1300, 340)
    page = Image.new("L", (WIDTH, HEIGHT), 255)
    ImageDraw.Draw(page).rectangle(box, fill=0)
    turned = page.rotate(degrees, translate=(15, 20), fillcolor=255)
    landed = turned.point([255 - v for v in range(256)]).getbbox()
    assert landed is not None
    moved = move_box(box, degrees, 15, 20)
    assert all(abs(a - b) <= 2 for a, b in zip(moved, landed, strict=True))


@pytest.mark.parametrize("damage", ["clean", "typical", "bad", "unreadable"])
def test_damage_depends_only_on_the_seed(damage: Damage) -> None:
    page = render("Some text").image
    first, _ = fax(page, [], damage, "seed", "HEADER")
    again, _ = fax(page, [], damage, "seed", "HEADER")
    other, _ = fax(page, [], damage, "another seed", "HEADER")
    assert first.tobytes() == again.tobytes()
    assert first.tobytes() != other.tobytes()


def test_key_names_pages_evidence_and_duplicates() -> None:
    built = build(TINY)
    assert problems(TINY, built) == []
    assert [p["page"] for p in built.key["pages"]] == [1, 2, 3, 4]
    assert built.key["pages"][1]["duplicate_of"] == 1
    crea, smear = built.key["findings"]
    assert [(e["page"], e["text"]) for e in crea["evidence"]] == [(1, "1.9")]
    assert [(e["page"], e["text"]) for e in smear["evidence"]] == [(4, None)]


def test_check_reports_a_finding_with_no_evidence() -> None:
    packet = replace(TINY, findings=(*TINY.findings, Finding("gone", "conflict", "Not marked.")))
    assert problems(packet, build(packet)) == ["gone: no evidence on any page"]


def test_evidence_for_an_unknown_id_is_an_error() -> None:
    with pytest.raises(ValueError, match="dose"):
        build(replace(TINY, decoys=()))


def test_a_changed_download_is_refused() -> None:
    with pytest.raises(SystemExit, match="Checksum mismatch"):
        verify(b"something else")
