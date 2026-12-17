"""Paperwork that many cases share: lab reports, medication lists, flowsheets, consents.

A case supplies the facts and these lay them out, so a form looks the same wherever it
appears. Values may carry an evidence id after a hash: `"1.9#crea"` is evidence for `crea`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from evals.packets.case import Damage, Document, Style

PAGES = "@PAGES@"  # build.py puts the packet's page count here

# Units and reference ranges. Where they depend on sex, the entry is (female, male).
REFERENCE: dict[str, tuple[str, str | tuple[str, str]]] = {
    "Glucose": ("mg/dL", "70-99"),
    "Urea nitrogen": ("mg/dL", "8-23"),
    "Creatinine": ("mg/dL", ("0.5-1.1", "0.7-1.3")),
    "eGFR": ("mL/min/1.73m2", "> 59"),
    "Sodium": ("mmol/L", "136-145"),
    "Potassium": ("mmol/L", "3.5-5.1"),
    "Chloride": ("mmol/L", "98-107"),
    "Carbon dioxide": ("mmol/L", "22-29"),
    "Calcium": ("mg/dL", "8.6-10.2"),
    "Magnesium": ("mg/dL", "1.6-2.6"),
    "ALT": ("U/L", "7-56"),
    "AST": ("U/L", "10-40"),
    "Albumin": ("g/dL", "3.5-5.0"),
    "WBC": ("K/uL", "4.0-11.0"),
    "Hemoglobin": ("g/dL", ("11.7-15.5", "13.2-17.1")),
    "Hematocrit": ("%", ("35.0-45.0", "38.5-50.0")),
    "MCV": ("fL", "80-100"),
    "Platelets": ("K/uL", "150-400"),
    "Ferritin": ("ng/mL", ("16-288", "24-380")),
    "Total cholesterol": ("mg/dL", "< 200"),
    "HDL cholesterol": ("mg/dL", ("> 49", "> 39")),
    "LDL cholesterol": ("mg/dL", "< 100"),
    "Triglycerides": ("mg/dL", "< 150"),
    "Hemoglobin A1c": ("%", "< 5.7"),
    "TSH": ("mIU/L", "0.40-4.50"),
    "Free T4": ("ng/dL", "0.8-1.8"),
    "INR": ("ratio", "0.9-1.1"),
    "NT-proBNP": ("pg/mL", "< 300"),
    "Digoxin": ("ng/mL", "0.5-2.0"),
    "Troponin I": ("ng/mL", "< 0.04"),
}


@dataclass(frozen=True)
class Site:
    name: str
    address: str
    phone: str
    style: Style = "sans"

    @property
    def head(self) -> str:
        return f"# {self.name}\n= {self.address} · Phone {self.phone}\n---\n"


@dataclass(frozen=True)
class Person:
    name: str
    born: str  # MM/DD/YYYY
    sex: str  # F or M
    mrn: str

    def line(self, mrn: str | None = None) -> str:
        return (
            f"**Patient:** {self.name}   **DOB:** {self.born}   **Sex:** {self.sex}   "
            f"**MRN:** {mrn or self.mrn}\n"
        )


def marked(value: str) -> str:
    """`1.9#crea` becomes `{{crea:1.9}}`."""
    text, _, mark = value.partition("#")
    return f"{{{{{mark}:{text}}}}}" if mark else text


def flag(value: str, reference: str) -> str:
    number = float(value.lstrip("<> "))
    if reference.startswith("<"):
        return "H" if number >= float(reference[1:]) else ""
    if reference.startswith(">"):
        return "L" if number <= float(reference[1:]) else ""
    low, high = (float(part) for part in reference.split("-"))
    return "L" if number < low else "H" if number > high else ""


def lab_table(values: dict[str, str], sex: str) -> str:
    rows = ["| Test | Result | Flag | Units | Reference range |"]
    for name, value in values.items():
        units, reference = REFERENCE[name]
        if isinstance(reference, tuple):
            reference = reference[0 if sex == "F" else 1]
        mark = flag(value.partition("#")[0], reference)
        rows.append(f"| {name} | {marked(value)} | {mark} | {units} | {reference} |")
    return "\n".join(rows)


def labs(
    site: Site,
    person: Person,
    collected: str,
    provider: str,
    panels: dict[str, dict[str, str]],
    comment: str = "",
    damage: Damage = "typical",
) -> Document:
    body = (
        site.head
        + person.line()
        + f"**Collected:** {collected}   **Ordered by:** {provider}   **Status:** FINAL\n\n"
    )
    for title, values in panels.items():
        body += f"## {title}\n{lab_table(values, person.sex)}\n\n"
    body += f"{comment}\n\n^ Results relate only to the specimen tested. End of report."
    return Document("lab_report", (body,), style=site.style, damage=damage)


def cover(
    site: Site, to: str, sender: str, date: str, about: str, message: str, hand: str = ""
) -> Document:
    body = f"""{site.head}
# FAX

**To:** {to}
**From:** {site.name}, {sender}
**Date:** {date}
**Pages:** {PAGES} including cover
**Re:** {about}

## Message
{message}

{"~ " + hand if hand else ""}

---
^ This fax may contain confidential health information protected by state and federal law. If you are not the intended recipient, any use, copying or disclosure is prohibited. Please call the sender at once and destroy all pages."""
    return Document("fax_cover", (body,), style=site.style, damage="clean")


def pages(
    kind: str,
    site: Site,
    person: Person,
    *bodies: str,
    title: str = "",
    damage: Damage = "typical",
    mrn: str | None = None,
) -> Document:
    """A document with the site's letterhead and the patient's details on every page."""
    total = len(bodies)
    built: list[str] = []
    for number, body in enumerate(bodies, 1):
        count = f"   (page {number} of {total})" if total > 1 else ""
        heading = f"**{title}**{count}\n" if title else ""
        built.append(site.head + person.line(mrn) + heading + body)
    return Document(kind, tuple(built), style=site.style, damage=damage)


def letter(
    site: Site, person: Person, date: str, to: str, signer: str, *bodies: str
) -> Document:
    built: list[str] = []
    for number, body in enumerate(bodies, 1):
        if number == 1:
            opening = f"{date}\n\n{to}\n\n**RE: {person.name}, DOB {person.born}**\n\n"
        else:
            opening = f"RE: {person.name}, DOB {person.born}   (page {number})\n\n"
        closing = ""
        if number == len(bodies):
            closing = f"\n\nSincerely,\n\n~ {signer.split(',')[0]}\n\n{signer}\n{site.name}"
        built.append(site.head + opening + body.strip() + closing)
    return Document("referral_letter", tuple(built), style="serif")


def med_list(
    site: Site,
    person: Person,
    date: str,
    rows: str,
    allergies: str,
    extra: str = "",
    damage: Damage = "typical",
) -> Document:
    """`rows` has one medication per line: name | dose | how taken | started."""
    table = "\n".join(f"| {line.strip()} |" for line in rows.strip().splitlines())
    body = f"""
## Medication list, printed {date}
| Medication | Dose | How taken | Started |
{table}

**Allergies:** {allergies}

{extra}"""
    return pages("medication_list", site, person, body, damage=damage)


def ecg(
    site: Site,
    person: Person,
    when: str,
    measures: str,
    reading: str,
    reader: str,
    damage: Damage = "typical",
) -> Document:
    """`measures` is: rate | PR | QRS | QT/QTc | axis."""
    body = f"""
**Recorded:** {when}

| Vent. rate | PR interval | QRS duration | QT / QTc | Axis |
| {measures} |

## Interpretation
{reading}

Confirmed by: {reader}
^ Interpretation only. The tracing is kept in the electronic archive."""
    return pages(
        "ecg_report", site, person, body, title="12-LEAD ELECTROCARDIOGRAM", damage=damage
    )


def face_sheet(
    site: Site, person: Person, address: str, phone: str, insurer: str, contact: str, doctor: str
) -> Document:
    body = f"""
| Field | Entry |
| Legal name | {person.name} |
| Address | {address} |
| Telephone | {phone} |
| Preferred language | English |
| Interpreter needed | No |
| Insurance | {insurer} |
| Emergency contact | {contact} |
| Primary care | {doctor} |
| Advance directive | Information offered |
| Communication | Voicemail allowed, portal active |

## Registration checklist
[X] Photo identification seen   [X] Insurance card copied   [X] Privacy notice offered   [X] Address confirmed

^ Registration data only. Not a clinical document. Verify insurance eligibility on the date of service."""
    return pages("face_sheet", site, person, body, title="PATIENT REGISTRATION", damage="clean")


def release(site: Site, person: Person, to: str, date: str) -> Document:
    body = f"""
I authorize {site.name} to send my health records to the recipient named below.

**Recipient:** {to}
**Purpose:** Continuing care
**Records:** Office notes, hospital records, test results, medication and allergy lists
**Expires:** One year from the date signed

## I understand that
1. I may cancel this authorization in writing at any time, except where it has already been acted on.
2. My treatment, payment and eligibility for benefits do not depend on signing this form.
3. Once sent, the records may no longer be protected by federal privacy rules in every case.
4. I may ask for a copy of this form and may look at the records that are sent.
5. There may be a charge for copies made for purposes other than my care.

**Sensitive records, included unless crossed out:** mental health, substance use treatment, HIV testing, genetic testing

**Signed:**
~ {person.name}
**Date:** {date}     **Relationship:** Self     **Witness:** front desk"""
    return pages("release_form", site, person, body, title="AUTHORIZATION TO RELEASE RECORDS")


def consent(site: Site, person: Person, procedure: str, doctor: str, date: str) -> Document:
    body = f"""
**Procedure:** {procedure}
**Performed by:** {doctor} and assistants chosen by the doctor

I have talked with my doctor about this procedure. The reason for it, how it is done, its likely benefits, the
other choices and what may happen without it have been explained in words I understand.

## Risks discussed
Bleeding, infection, reaction to medicines or contrast, injury to nearby structures, blood clots, irregular
heartbeat, kidney injury, stroke, heart attack, the need for further procedures, and death.

## I also agree to
[X] Sedation or anesthesia as judged necessary
[X] Blood or blood products if needed
[X] Examination and disposal of any tissue removed
[ ] Presence of observers for teaching

I know that medicine is not an exact science and that no one has promised me a particular result. My questions
have been answered. I may change my mind at any time before the procedure begins.

**Patient signature:**
~ {person.name}
**Date:** {date}     **Interpreter used:** No     **Witness:** RN on duty"""
    return pages("consent_form", site, person, body, title="CONSENT TO PROCEDURE")


def vitals(
    site: Site,
    person: Person,
    date: str,
    unit: str,
    pulse: int,
    systolic: int,
    oxygen: int,
    note: str,
    rhythm: str = "Sinus",
    start: int = 0,
    before: tuple[int, int, str] | None = None,
) -> Document:
    """A day of four-hourly observations scattered round the values given.

    `start` is the hour charting begins. `before` is (hour, pulse, rhythm): what was charted
    until that hour, for a day when the rhythm changed.
    """
    rng = random.Random(f"{person.mrn}:{date}")
    rows = ["| Time | Temp F | Pulse | Rhythm | Resp | BP | SpO2 % | Pain 0-10 |"]
    for hour in range(start, 24, 4):
        top = systolic + rng.randint(-7, 7)
        rate, beat = (before[1], before[2]) if before and hour < before[0] else (pulse, rhythm)
        rows.append(
            f"| {hour:02}:00 | {98 + rng.randint(0, 9) / 10} | {rate + rng.randint(-5, 5)} | {beat} "
            f"| {rng.randint(14, 19)} | {top}/{round(top * 0.58) + rng.randint(-3, 3)} "
            f"| {min(99, oxygen + rng.randint(-1, 1))} | {rng.randint(0, 3)} |"
        )
    table = "\n".join(rows)
    body = f"""
**Date:** {date}   **Unit:** {unit}

{table}

## Shift checks
| Check | Day | Evening | Night |
| Call light in reach | yes | yes | yes |
| Side rails up x2 | yes | yes | yes |
| Turned or walked | yes | yes | asleep |
| Skin intact at pressure points | yes | yes | yes |
| Line sites clean and dry | yes | yes | yes |
| Patient identity band checked | yes | yes | yes |

## Nursing comment
{note}

^ Entries are charted by exception. Initials on file in the unit signature log."""
    return pages("nursing_flowsheet", site, person, body, title="NURSING FLOWSHEET")


def mar(site: Site, person: Person, date: str, allergies: str, rows: str, note: str = "") -> Document:
    """`rows` has one order per line: medication | dose and route | times given."""
    table = "\n".join(f"| {line.strip()} |" for line in rows.strip().splitlines())
    body = f"""
**Date:** {date}   **Allergies:** {allergies}

| Medication | Dose and route | Given |
{table}

{note}

## Codes
G given   H held by order   R refused   N not available   S self-administered

^ Two identifiers were checked before each dose. Barcode scanning compliance is reported monthly by unit."""
    return pages("medication_administration", site, person, body, title="MEDICATION ADMINISTRATION")


def duplicate(document: Document, page: int = 1, damage: Damage = "bad") -> Document:
    """A second, worse copy of one page that is already in the packet."""
    return replace(
        document, pages=(document.pages[page - 1],), duplicate=True, damage=damage, whole_page=None
    )


def unreadable(document: Document, finding: str) -> Document:
    return replace(document, damage="unreadable", whole_page=finding)


def misfiled(document: Document, patient: str, finding: str) -> Document:
    return replace(document, patient=patient, whole_page=finding)
