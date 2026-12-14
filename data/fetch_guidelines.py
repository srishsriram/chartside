"""Download the public-domain guideline corpus into data/guidelines/ as Markdown.

    uv run python data/fetch_guidelines.py

Sources are USPSTF recommendation statements and CDC guidance, both works of the
US federal government. Only the text is kept: each page becomes one Markdown file
with a provenance line, then `# Section` headers that the ingestion chunker splits
on. Per source, `drop` removes whole sections (methods, evidence reviews) and
`stop` ends the page (tools, references), so the corpus holds what a clinician
would look up. Re-run to refresh; review the diff before committing.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

OUT_DIR = Path(__file__).parent / "guidelines"
USER_AGENT = "Mozilla/5.0 (compatible; chartside-fetch/0.1)"
USPSTF = "https://www.uspreventiveservicestaskforce.org/uspstf/recommendation/"
USPSTF_STOP = (
    "Additional Tools and Resources",
    "Other Related USPSTF Recommendations",
    "Supporting Evidence",
    "Scope of Review",
    "Response to Public Comment",
)


@dataclass(frozen=True)
class Source:
    slug: str
    url: str
    drop: tuple[str, ...] = ()
    stop: tuple[str, ...] = USPSTF_STOP
    extra: dict[str, str] = field(default_factory=lambda: {})


SOURCES = [
    Source("uspstf-hypertension-screening", USPSTF + "hypertension-in-adults-screening"),
    Source(
        "uspstf-prediabetes-diabetes-screening",
        USPSTF + "screening-for-prediabetes-and-type-2-diabetes",
    ),
    Source(
        "uspstf-statin-primary-prevention", USPSTF + "statin-use-in-adults-preventive-medication"
    ),
    Source("uspstf-colorectal-cancer-screening", USPSTF + "colorectal-cancer-screening"),
    Source("uspstf-breast-cancer-screening", USPSTF + "breast-cancer-screening"),
    Source("uspstf-lung-cancer-screening", USPSTF + "lung-cancer-screening"),
    Source("uspstf-osteoporosis-screening", USPSTF + "osteoporosis-screening"),
    Source(
        "uspstf-depression-screening-adults", USPSTF + "screening-depression-suicide-risk-adults"
    ),
    Source(
        "uspstf-falls-prevention-older-adults",
        USPSTF + "falls-prevention-community-dwelling-older-adults-interventions",
    ),
    Source(
        "uspstf-aspirin-cvd-prevention",
        USPSTF + "aspirin-to-prevent-cardiovascular-disease-preventive-medication",
    ),
    Source(
        "cdc-adult-immunization-schedule",
        "https://www.cdc.gov/vaccines/hcp/imz-schedules/adult-age.html",
        drop=("Download the Schedule",),
        stop=("Additional Information",),
    ),
    Source(
        "cdc-opioid-prescribing-2022",
        "https://www.cdc.gov/mmwr/volumes/71/rr/rr7103a1.htm",
        drop=("Introduction", "Clinical Practice Guideline Development Methods"),
        stop=("Conclusion", "References", "Acknowledgments"),
    ),
]

# Page furniture that survives tag filtering (buttons rendered as links, sign-ups).
NOISE = (
    "Expand All",
    "Read the Full Recommendation",
    "Get email updates",
    "Compliant version of the schedule",
)
SKIP_TAGS = {
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "noscript",
    "svg",
    "button",
}
HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4}
BLOCKS = {"p", "li", "dd", "dt", "caption", "blockquote", "figcaption", "div", "section"}
CELLS = {"td", "th"}


class TextBlocks(HTMLParser):
    """Flatten HTML into ("h", level, text) headings and ("p", 0, text) blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[tuple[str, int, str]] = []
        self.skip_depth = 0
        self.buffer: list[str] = []
        self.heading: int | None = None
        self.row: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = dict(attrs).get("class") or ""
        if self.skip_depth or tag in SKIP_TAGS or "visually-hidden" in classes:
            if tag not in {"br", "img", "hr", "input", "meta", "link"}:
                self.skip_depth += 1
            return
        if tag in HEADINGS:
            self.flush()
            self.heading = HEADINGS[tag]
        elif tag == "tr":
            self.flush()
            self.row = []
        elif tag in CELLS or tag in BLOCKS:
            self.flush()
        elif tag == "br":
            self.buffer.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            if tag not in {"br", "img", "hr", "input", "meta", "link"}:
                self.skip_depth -= 1
            return
        if tag in HEADINGS:
            text = self.take()
            if text and self.heading is not None:
                self.items.append(("h", self.heading, text))
            self.heading = None
        elif tag in CELLS:
            text = self.take()
            if self.row is not None and text:
                self.row.append(text)
        elif tag == "tr":
            if self.row:
                self.items.append(("p", 0, " | ".join(self.row)))
            self.row = None
        elif tag in BLOCKS:
            self.flush()

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.buffer.append(data)

    def take(self) -> str:
        text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
        self.buffer = []
        return text

    def flush(self) -> None:
        if self.heading is not None or self.row is not None:
            return
        text = self.take()
        if text:
            self.items.append(("p", 0, text))


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def select_sections(
    items: list[tuple[str, int, str]], source: Source
) -> tuple[str, list[tuple[str, list[str]]]]:
    """(title, [(section, paragraphs)]) from the first h1 up to a stop heading."""
    title = ""
    sections: list[tuple[str, list[str]]] = []
    dropping_level: int | None = None
    parents: dict[int, str] = {}
    for kind, level, text in items:
        if kind == "h":
            if level == 1 and not title:
                title = text
                sections.append(("Overview", []))
                continue
            if not title:
                continue
            if any(text.startswith(stop) for stop in source.stop):
                break
            if dropping_level is not None and level <= dropping_level:
                dropping_level = None
            if text in source.drop:
                dropping_level = level
            if dropping_level is not None:
                continue
            parents = {lv: name for lv, name in parents.items() if lv < level}
            parents[level] = text
            parent = parents.get(level - 1)
            sections.append((f"{parent}: {text}" if parent and level >= 4 else text, []))
        elif title and dropping_level is None and sections and not text.startswith(NOISE):
            sections[-1][1].append(text)
    return title, [(name, paras) for name, paras in sections if paras]


def to_markdown(source: Source, title: str, sections: list[tuple[str, list[str]]]) -> str:
    lines = [
        f"<!-- source: {source.url} | retrieved: {date.today().isoformat()} | "
        "public domain (US federal government work) -->",
        f"title: {title}",
        "",
    ]
    for name, paras in sections:
        lines += [f"# {name}", "", *[p + "\n" for p in paras]]
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        parser = TextBlocks()
        parser.feed(fetch(source.url))
        title, sections = select_sections(parser.items, source)
        if not title or not sections:
            print(f"FAILED {source.slug}: no title or sections found", file=sys.stderr)
            continue
        text = to_markdown(source, title, sections)
        (OUT_DIR / f"{source.slug}.md").write_text(text, encoding="utf-8")
        words = sum(len(p.split()) for _, paras in sections for p in paras)
        print(f"{source.slug}: {len(sections)} sections, {words} words - {title}")


if __name__ == "__main__":
    main()
