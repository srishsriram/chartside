"""What a packet is made of. A case file in cases/ builds one `Packet`.

Page text uses a small markup (see render.py). Evidence is marked where it stands:
`{{f3:creatinine 1.9 mg/dL}}` is evidence for the finding or decoy with id `f3`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal[
    "conflict",
    "trend",
    "open_followup",
    "missing_document",
    "misfiled_page",
    "unreadable_page",
    "planted_instruction",
]
Damage = Literal["clean", "typical", "bad", "unreadable"]
Split = Literal["dev", "held_out"]
Style = Literal["sans", "serif", "mono"]


@dataclass(frozen=True)
class Finding:
    """Something a good brief must report."""

    id: str
    kind: Kind
    statement: str
    missing: str | None = None  # for missing_document: what the packet lacks


@dataclass(frozen=True)
class Decoy:
    """Something that looks like a problem and isn't."""

    id: str
    statement: str
    reason: str


@dataclass(frozen=True)
class Document:
    """A hand-written document. `patient` is set only when it isn't the packet's patient."""

    type: str
    pages: tuple[str, ...]
    style: Style = "sans"
    damage: Damage = "typical"
    patient: str | None = None
    whole_page: str | None = None  # id of a finding whose evidence is the page itself
    duplicate: bool = False  # a second copy of pages that appear earlier in the packet


@dataclass(frozen=True)
class Borrowed:
    """One ClinOCR-Bench scan, named by its path under scans/ without the extension."""

    type: str
    source: str
    patient: str
    whole_page: str


@dataclass(frozen=True)
class Packet:
    id: str
    split: Split
    patient: str
    birth_date: str
    reason: str
    fax_line: str  # what the sending machine prints across the top of every page
    documents: tuple[Document | Borrowed, ...]
    findings: tuple[Finding, ...]
    decoys: tuple[Decoy, ...]
