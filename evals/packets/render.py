"""Draw one page of case text and record where each piece of evidence lands.

Markup, one block per line:

    # Heading          centred, large
    = centred line     for letterheads
    ## Section         bold
    | a | b |          table row; the first row of a table is its header
    ---                rule
    ~ text             handwriting
    ^ text             small print
    text               wrapped paragraph; a blank line adds a gap

Inline: `**bold**` and `{{id:evidence}}`. Three or more spaces make a wide gap. A text line
of RUN_ON characters or more continues on the next one, unless that starts with `**` or
a list number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from evals.packets.case import Style

FONTS = Path(__file__).resolve().parent / "fonts"
FACES: dict[str, tuple[str, str]] = {
    "sans": ("PT_Sans-Web-Regular.ttf", "PT_Sans-Web-Bold.ttf"),
    "serif": ("PT_Serif-Web-Regular.ttf", "PT_Serif-Web-Bold.ttf"),
    "mono": ("CourierPrime-Regular.ttf", "CourierPrime-Bold.ttf"),
    "hand": ("NothingYouCouldDo.ttf", "NothingYouCouldDo.ttf"),
}
WIDTH, HEIGHT = 1700, 2200  # US letter at 200 dpi, the resolution of a fine-mode fax
LEFT, RIGHT, TOP, BOTTOM = 150, 1550, 130, 2090
BODY, CELL, SMALL, HEADING = 31, 28, 22, 44
CELL_PAD = 10
RUN_ON = 88
INLINE = re.compile(r"\{\{(\w+):(.+?)\}\}|\*\*(.+?)\*\*")

Box = tuple[int, int, int, int]


@dataclass
class Mark:
    """One marked phrase. A phrase that wraps has one box per line."""

    id: str
    text: str
    boxes: list[Box] = field(default_factory=lambda: [])


@dataclass
class Rendered:
    image: Image.Image
    marks: list[Mark]
    text: str


@dataclass(frozen=True)
class Word:
    text: str
    bold: bool
    mark: int | None  # index into the page's marks
    space: int  # spaces before it: 0, 1, or 4 for a wide gap


@lru_cache
def font(style: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / FACES[style][int(bold)]), size)


def plain(text: str) -> str:
    return INLINE.sub(lambda m: m.group(2) or m.group(3), text)


class PageWriter:
    def __init__(self, style: Style) -> None:
        self.style = style
        self.image = Image.new("L", (WIDTH, HEIGHT), 255)
        self.draw = ImageDraw.Draw(self.image)
        self.marks: list[Mark] = []
        self.y = TOP

    def words(self, text: str, bold: bool) -> list[Word]:
        found: list[Word] = []
        space = 0

        def add(segment: str, is_bold: bool, mark: int | None) -> None:
            nonlocal space
            for part in re.findall(r"\s+|\S+", segment):
                if part.isspace():
                    space = 4 if len(part) > 2 else 1
                else:
                    found.append(Word(part, is_bold, mark, space))
                    space = 0

        end = 0
        for m in INLINE.finditer(text):
            add(text[end : m.start()], bold, None)
            if m.group(1):
                self.marks.append(Mark(m.group(1), m.group(2)))
                add(m.group(2), bold, len(self.marks) - 1)
            else:
                add(m.group(3), True, None)
            end = m.end()
        add(text[end:], bold, None)
        return found

    def flow(
        self,
        text: str,
        x0: int,
        x1: int,
        y: int,
        size: int = BODY,
        style: str | None = None,
        bold: bool = False,
        centre: bool = False,
    ) -> int:
        """Draw wrapped text between x0 and x1. Returns the y below it."""
        style = style or self.style
        gap = font(style, size).getlength(" ")
        line_height = round(size * 1.32)
        lines: list[list[tuple[Word, float]]] = [[]]
        x = 0.0
        for word in self.words(text, bold):
            width = font(style, size, word.bold).getlength(word.text)
            lead = gap * word.space if lines[-1] else 0.0
            if lines[-1] and word.space and x + lead + width > x1 - x0:
                lines.append([])
                x = lead = 0.0
            lines[-1].append((word, x + lead))
            x += lead + width
            if x > x1 - x0 + 1:
                raise ValueError(f"Too wide for its column: {plain(text)!r}")
        for line in lines:
            if not line:
                continue
            last, last_x = line[-1]
            length = last_x + font(style, size, last.bold).getlength(last.text)
            shift = (x1 - x0 - length) / 2 if centre else 0.0
            self.draw_line(line, x0 + shift, y, size, style)
            y += line_height
        return y

    def draw_line(
        self, line: list[tuple[Word, float]], x0: float, y: int, size: int, style: str
    ) -> None:
        spans: dict[int, Box] = {}
        for word, x in line:
            face = font(style, size, word.bold)
            at = (x0 + x, float(y))
            self.draw.text(at, word.text, font=face, fill=0)
            if word.mark is not None:
                a, b, c, d = (round(v) for v in self.draw.textbbox(at, word.text, font=face))
                old = spans.get(word.mark, (a, b, c, d))
                spans[word.mark] = (
                    min(old[0], a),
                    min(old[1], b),
                    max(old[2], c),
                    max(old[3], d),
                )
        for mark, box in spans.items():
            self.marks[mark].boxes.append(box)

    def table(self, rows: list[list[str]]) -> None:
        count = len(rows[0])
        if any(len(r) != count for r in rows):
            raise ValueError(f"Uneven table: {rows[0]}")
        # Each column fits its widest word; what is left is shared by text length.
        face = font(self.style, CELL, True)
        cells = [[plain(r[c]) for r in rows] for c in range(count)]
        need = [
            max((face.getlength(w) for cell in column for w in cell.split()), default=0)
            + 2 * CELL_PAD
            + 4
            for column in cells
        ]
        spare = RIGHT - LEFT - sum(need)
        if spare < 0:
            raise ValueError(f"Table too wide: {rows[0]}")
        share = [min(max(len(cell) for cell in column), 42) + 1 for column in cells]
        edges = [LEFT]
        for least, part in zip(need, share, strict=True):
            edges.append(edges[-1] + int(least + spare * part / sum(share)))
        edges[-1] = RIGHT
        for i, row in enumerate(rows):
            top = self.y
            bottoms = [
                self.flow(
                    cell, edges[c] + CELL_PAD, edges[c + 1] - CELL_PAD, top + 5, CELL, bold=i == 0
                )
                for c, cell in enumerate(row)
            ]
            self.y = max([*bottoms, top + 42]) + 4
            for x in edges:
                self.draw.line([(x, top), (x, self.y)], fill=0, width=2)
            self.draw.line([(LEFT, top), (RIGHT, top)], fill=0, width=2)
            self.draw.line([(LEFT, self.y), (RIGHT, self.y)], fill=0, width=2)
        self.y += 14

    def block(self, line: str) -> None:
        if line == "---":
            self.draw.line([(LEFT, self.y + 8), (RIGHT, self.y + 8)], fill=0, width=3)
            self.y += 22
        elif line.startswith("## "):
            self.y = self.flow(line[3:], LEFT, RIGHT, self.y + 8, BODY + 2, bold=True) + 2
        elif line.startswith("# "):
            self.y = self.flow(line[2:], LEFT, RIGHT, self.y, HEADING, bold=True, centre=True) + 6
        elif line.startswith("= "):
            self.y = self.flow(line[2:], LEFT, RIGHT, self.y, 27, centre=True)
        elif line.startswith("~ "):
            self.y = self.flow(line[2:], LEFT + 20, RIGHT, self.y + 4, 40, style="hand") + 4
        elif line.startswith("^ "):
            self.y = self.flow(line[2:], LEFT, RIGHT, self.y, SMALL)
        elif line:
            self.y = self.flow(line, LEFT, RIGHT, self.y)
        else:
            self.y += 20


def source_lines(body: str) -> list[str]:
    """The markup lines, with wrapped paragraphs joined back into one line each."""
    lines: list[str] = []
    runs_on = False
    for raw in body.strip().splitlines():
        line = raw.strip()
        is_text = bool(line) and not re.match(r"#|=|\||~|\^|---", line)
        if runs_on and is_text and not re.match(r"\*\*|\d+\. ", line):
            lines[-1] += " " + line
        else:
            lines.append(line)
        runs_on = is_text and len(line) >= RUN_ON
    return lines


def page_text(body: str) -> str:
    """The page's text without markup: the ground truth for reading it."""
    lines: list[str] = []
    for line in source_lines(body):
        line = re.sub(r" {3,}", "   ", plain(line))
        if line == "---":
            continue
        if line.startswith("|"):
            line = "\t".join(cell.strip() for cell in line.strip("|").split("|"))
        lines.append(re.sub(r"^(#{1,2}|=|~|\^) ", "", line))
    return "\n".join(lines)


def render(body: str, style: Style = "sans") -> Rendered:
    page = PageWriter(style)
    rows: list[list[str]] = []
    for line in [*source_lines(body), ""]:
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip("|").split("|")])
            continue
        if rows:
            page.table(rows)
            rows = []
        page.block(line)
    if page.y > BOTTOM + 20:
        raise ValueError(f"Page overflows by {page.y - BOTTOM} px: {plain(body.strip()[:60])!r}")
    return Rendered(page.image, page.marks, page_text(body))
