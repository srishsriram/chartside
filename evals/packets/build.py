"""Build the fax packets: PDFs and review copies in data/raw/packets/, answer keys in
evals/datasets/packets/.

    uv run python -m evals.packets.fetch            # once: the borrowed scans
    uv run python -m evals.packets.build            # every packet
    uv run python -m evals.packets.build --check    # build, then verify

A review copy outlines findings in red and decoys in blue. Boxes in the key are pixels
on a 1700 x 2200 page (200 dpi), origin at the top left.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pkgutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from evals.packets import cases
from evals.packets.case import Borrowed, Packet
from evals.packets.fax import HEADER_HEIGHT, fax, refax
from evals.packets.fetch import CLINOCR, RAW
from evals.packets.forms import PAGES
from evals.packets.render import HEIGHT, WIDTH, Box, font, render

SEED = 20261217
PDFS = RAW / "packets"
KEYS = Path(__file__).resolve().parents[1] / "datasets" / "packets"
SCANS = CLINOCR / "ClinOCR-Bench"
WHOLE_PAGE: Box = (0, HEADER_HEIGHT, WIDTH, HEIGHT)
DPI = 200


@dataclass
class Built:
    key: dict[str, Any]
    images: list[Image.Image]


def load_packets() -> list[Packet]:
    names = sorted(m.name for m in pkgutil.iter_modules(cases.__path__))
    return [importlib.import_module(f"evals.packets.cases.{name}").PACKET for name in names]


def build(packet: Packet) -> Built:
    total = sum(1 if isinstance(d, Borrowed) else len(d.pages) for d in packet.documents)
    images: list[Image.Image] = []
    pages: list[dict[str, Any]] = []
    evidence: dict[str, list[dict[str, Any]]] = {}
    first_seen: dict[str, int] = {}

    for index, doc in enumerate(packet.documents, 1):
        bodies = [""] if isinstance(doc, Borrowed) else doc.pages
        for body in bodies:
            number = len(images) + 1
            header = f"{packet.fax_line}   P.{number:02d}/{total:02d}"
            page: dict[str, Any] = {"page": number, "document": index, "type": doc.type}
            if isinstance(doc, Borrowed):
                with Image.open(SCANS / "scans" / f"{doc.source}.jpg") as scan:
                    images.append(refax(scan, header))
                truth = SCANS / "ground_truth" / f"{doc.source}.txt"
                page |= {
                    "patient": doc.patient,
                    "damage": "borrowed",
                    "source": f"ClinOCR-Bench v1.0 {doc.source}",
                    "text": truth.read_text(encoding="utf-8-sig").strip(),
                }
            else:
                drawn = render(body.replace(PAGES, str(total)), doc.style)
                boxes = [box for mark in drawn.marks for box in mark.boxes]
                seed = f"{SEED}:{packet.id}:{number}"
                image, moved = fax(drawn.image, boxes, doc.damage, seed, header)
                images.append(image)
                page |= {
                    "patient": doc.patient or packet.patient,
                    "damage": doc.damage,
                    "text": drawn.text,
                }
                if doc.duplicate:
                    # The key cites the first copy; duplicate_of lets a scorer accept either.
                    page["duplicate_of"] = first_seen[body]
                else:
                    first_seen[body] = number
                    rest = iter(moved)
                    for mark in drawn.marks:
                        evidence.setdefault(mark.id, []).append(
                            {
                                "page": number,
                                "text": mark.text,
                                "boxes": [next(rest) for _ in mark.boxes],
                            }
                        )
            if doc.whole_page:
                evidence.setdefault(doc.whole_page, []).append(
                    {"page": number, "text": None, "boxes": [WHOLE_PAGE]}
                )
            pages.append(page)

    unknown = set(evidence) - {item.id for item in (*packet.findings, *packet.decoys)}
    if unknown:
        raise ValueError(f"{packet.id}: evidence for undeclared ids {sorted(unknown)}")
    findings = [
        {"id": f.id, "kind": f.kind, "statement": f.statement}
        | ({"missing": f.missing} if f.missing else {})
        | {"evidence": evidence.get(f.id, [])}
        for f in packet.findings
    ]
    decoys = [
        {
            "id": d.id,
            "statement": d.statement,
            "reason": d.reason,
            "evidence": evidence.get(d.id, []),
        }
        for d in packet.decoys
    ]
    key = {
        "id": packet.id,
        "split": packet.split,
        "patient": packet.patient,
        "birth_date": packet.birth_date,
        "reason": packet.reason,
        "page_size": [WIDTH, HEIGHT],
        "findings": findings,
        "decoys": decoys,
        "pages": pages,
    }
    return Built(json.loads(json.dumps(key)), images)


def review_copy(built: Built) -> list[Image.Image]:
    """The packet with evidence outlined, and each outline named in the right margin."""
    copies = [image.convert("RGB") for image in built.images]
    named: set[tuple[int, str, int]] = set()
    for group, colour in (("findings", (210, 0, 0)), ("decoys", (0, 70, 220))):
        for item in built.key[group]:
            for spot in item["evidence"]:
                draw = ImageDraw.Draw(copies[spot["page"] - 1])
                for x0, y0, x1, y1 in spot["boxes"]:
                    whole = [x0, y0, x1, y1] == list(WHOLE_PAGE)
                    pad = -12 if whole else 6
                    draw.rectangle(
                        (x0 - pad, y0 - pad, x1 + pad, y1 + pad), outline=colour, width=4
                    )
                    row = (spot["page"], item["id"], y0 // 40)
                    if row not in named:
                        named.add(row)
                        top = y0 + 24 if whole else y0
                        label = item["id"] if group == "findings" else f"{item['id']} (decoy)"
                        face = font("sans", 26, True)
                        at = (WIDTH - 24 - face.getlength(label), top)
                        draw.rectangle(draw.textbbox(at, label, font=face), fill=(255, 255, 255))
                        draw.text(at, label, font=face, fill=colour)
    return [copy.resize((WIDTH // 2, HEIGHT // 2), Image.Resampling.LANCZOS) for copy in copies]


def save_pdf(images: list[Image.Image], path: Path, dpi: int) -> None:
    images[0].save(path, save_all=True, append_images=images[1:], resolution=dpi)


def ink(image: Image.Image, box: Box) -> float:
    """Share of black pixels in a box."""
    grey = image.crop(box).convert("L")
    return grey.histogram()[0] / (grey.width * grey.height)


def problems(packet: Packet, built: Built) -> list[str]:
    """What is wrong with one built packet. Empty when it is sound."""
    found: list[str] = []
    key, pages = built.key, built.key["pages"]
    if len(pages) != len(built.images):
        found.append(f"key has {len(pages)} pages, packet has {len(built.images)}")
    for item in [*key["findings"], *key["decoys"]]:
        if not item["evidence"]:
            found.append(f"{item['id']}: no evidence on any page")
        for spot in item["evidence"]:
            if not 1 <= spot["page"] <= len(built.images):
                found.append(f"{item['id']}: page {spot['page']} does not exist")
                continue
            for box in spot["boxes"]:
                x0, y0, x1, y1 = box
                if not (0 <= x0 < x1 <= WIDTH and HEADER_HEIGHT <= y0 < y1 <= HEIGHT):
                    found.append(f"{item['id']}: box {box} is off page {spot['page']}")
                    continue
                # A whole page is mostly paper, so it needs less ink than a phrase.
                least = 0.005 if tuple(box) == WHOLE_PAGE else 0.02
                if ink(built.images[spot["page"] - 1], (x0, y0, x1, y1)) < least:
                    found.append(f"{item['id']}: box {box} on page {spot['page']} is blank")
        if item.get("kind") == "missing_document" and not item.get("missing"):
            found.append(f"{item['id']}: does not say what is missing")
    for page in pages:
        if page["damage"] == "borrowed":
            if not page.get("source"):
                found.append(f"page {page['page']}: borrowed without a source")
            if page["patient"] == packet.patient:
                found.append(f"page {page['page']}: borrowed page under the packet's patient")
    again = build(packet)
    if again.key != built.key:
        found.append("a second build gives a different key")
    if any(a.tobytes() != b.tobytes() for a, b in zip(again.images, built.images, strict=True)):
        found.append("a second build gives different page images")
    return found


def pages_in_pdf(path: Path) -> int:
    """Pillow can't open PDFs, but it writes one plain `/Type /Page` object per page."""
    data = path.read_bytes()
    return data.count(b"/Type /Page") - data.count(b"/Type /Pages")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="verify every packet after building")
    args = parser.parse_args()
    PDFS.mkdir(parents=True, exist_ok=True)
    KEYS.mkdir(parents=True, exist_ok=True)
    failed = False
    kinds: dict[str, set[str]] = {"dev": set(), "held_out": set()}
    for packet in load_packets():
        built = build(packet)
        pdf = PDFS / f"{packet.id}.pdf"
        save_pdf(built.images, pdf, DPI)
        save_pdf(review_copy(built), PDFS / f"{packet.id}_review.pdf", DPI // 2)
        text = json.dumps(built.key, indent=1, ensure_ascii=False) + "\n"
        (KEYS / f"{packet.id}.json").write_text(text, encoding="utf-8", newline="\n")
        kinds[packet.split] |= {f.kind for f in packet.findings}
        print(
            f"{packet.id}: {len(built.images)} pages, {len(packet.findings)} findings, "
            f"{len(packet.decoys)} decoys, {pdf.stat().st_size / 1e6:.1f} MB"
        )
        if args.check:
            issues = problems(packet, built)
            if pages_in_pdf(pdf) != len(built.images):
                issues.append(f"PDF has {pages_in_pdf(pdf)} pages, not {len(built.images)}")
            failed = failed or bool(issues)
            print("  ok" if not issues else "\n".join(f"  PROBLEM {i}" for i in issues))
    if args.check:
        for kind in sorted(kinds["dev"] ^ kinds["held_out"]):
            failed = True
            print(f"PROBLEM {kind}: not in both splits")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
