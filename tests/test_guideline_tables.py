"""Merged table cells keep their column headers (the CDC schedule's age groups)."""

from data.fetch_guidelines import TextBlocks

SCHEDULE = """
<table>
<tr><th>Vaccine</th><th colspan="2">19-49 years</th><th colspan="2">50-64 years</th>
    <th colspan="2">&ge;65 years</th></tr>
<tr><th>Flu A</th><td class="schedule-yellow" colspan="4">1 dose</td>
    <td class="schedule-yellow" colspan="2" rowspan="2">1 dose<br>(high-dose preferred)</td></tr>
<tr><th>Flu B</th><td class="schedule-purple" colspan="4">Transplant <p>only</p></td></tr>
<tr><th>RSV</th><td class="schedule-gray" colspan="2"></td>
    <td class="schedule-purple" colspan="2">50 through 74 years</td>
    <td class="schedule-purple"></td><td class="schedule-yellow">75 and older</td></tr>
</table>
"""


def lines(html: str) -> list[str]:
    parser = TextBlocks()
    parser.feed(html)
    return [text for _, _, text in parser.items]


def test_each_line_names_its_ages_and_strength() -> None:
    risk = "recommended only with an additional risk factor or indication"
    assert lines(SCHEDULE) == [
        "Flu A, 19-49 years and 50-64 years: 1 dose (recommended).",
        "Flu A, \u226565 years: 1 dose (high-dose preferred) (recommended).",
        f"Flu B, 19-49 years and 50-64 years: Transplant only ({risk}).",
        "Flu B, \u226565 years: 1 dose (high-dose preferred) (recommended).",
        "RSV, 19-49 years: no guidance or not applicable.",
        f"RSV, 50-64 years: 50 through 74 years ({risk}).",
        f"RSV, \u226565 years: 50 through 74 years ({risk}); 75 and older (recommended).",
    ]


def test_plain_table_stays_one_line_per_row() -> None:
    html = "<table><tr><td>a</td><td></td><td>b</td></tr><tr><td>c</td></tr></table>"
    assert lines(html) == ["a | b", "c"]
