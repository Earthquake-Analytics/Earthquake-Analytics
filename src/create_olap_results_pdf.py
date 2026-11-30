"""Build a professor-ready PDF from the existing OLAP CSV exports."""

from __future__ import annotations

import csv
import textwrap
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "reports" / "olap_exports"
OUTPUT = ROOT / "reports" / "earthquake_olap_results.pdf"
PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN = 46

NAVY = (0.09, 0.18, 0.31)
BLUE = (0.16, 0.43, 0.70)
TEAL = (0.08, 0.55, 0.55)
PALE = (0.92, 0.95, 0.98)
MID = (0.35, 0.40, 0.47)
LIGHT = (0.84, 0.87, 0.90)
GREEN = (0.12, 0.48, 0.32)
WHITE = (1.0, 1.0, 1.0)


def read_csv(name: str, expected_rows: int) -> list[dict[str, str]]:
    path = EXPORTS / name
    with path.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or any(not field for field in reader.fieldnames):
            raise ValueError(f"{path} has no valid CSV header")
        rows = list(reader)
    if len(rows) != expected_rows:
        raise ValueError(
            f"{path} has {len(rows)} data rows; expected {expected_rows}"
        )
    return rows


def pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def color_command(color: tuple[float, float, float], stroke: bool = False) -> str:
    operator = "RG" if stroke else "rg"
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} {operator}"


class Page:
    def __init__(self, number: int) -> None:
        self.number = number
        self.commands: list[str] = []
        self.text(MARGIN, 800, "EARTHQUAKE AND SEISMIC EVENT ANALYTICS", 8, MID)
        self.line(MARGIN, 790, PAGE_WIDTH - MARGIN, 790, LIGHT, 0.7)
        self.line(MARGIN, 42, PAGE_WIDTH - MARGIN, 42, LIGHT, 0.7)
        self.text(MARGIN, 27, "USGS ComCat snapshot | 2024-2025 | Minimum magnitude 4.5", 8, MID)
        self.text(PAGE_WIDTH - MARGIN - 40, 27, f"Page {number} of 3", 8, MID)

    def text(
        self,
        x: float,
        y: float,
        value: Any,
        size: float = 10,
        color: tuple[float, float, float] = NAVY,
        font: str = "F1",
    ) -> None:
        cleaned = str(value).encode("cp1252", "replace").decode("cp1252")
        self.commands.append(
            f"BT {color_command(color)} /{font} {size:.1f} Tf "
            f"1 0 0 1 {x:.1f} {y:.1f} Tm ({pdf_escape(cleaned)}) Tj ET"
        )

    def wrapped(
        self,
        x: float,
        y: float,
        value: str,
        width_chars: int = 78,
        size: float = 9,
        leading: float = 13,
        color: tuple[float, float, float] = NAVY,
    ) -> float:
        lines = textwrap.wrap(value, width=width_chars, break_long_words=False)
        for line in lines:
            self.text(x, y, line, size, color)
            y -= leading
        return y

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: tuple[float, float, float] = LIGHT,
        width: float = 1,
    ) -> None:
        self.commands.append(
            f"{color_command(color, stroke=True)} {width:.2f} w "
            f"{x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S"
        )

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: tuple[float, float, float],
        stroke: tuple[float, float, float] | None = None,
    ) -> None:
        command = f"{color_command(fill)} "
        if stroke is not None:
            command += f"{color_command(stroke, stroke=True)} 0.7 w "
        command += f"{x:.1f} {y:.1f} {width:.1f} {height:.1f} re "
        command += "B" if stroke is not None else "f"
        self.commands.append(command)

    def title(self, heading: str, subtitle: str) -> None:
        self.text(MARGIN, 758, heading, 23, NAVY, "F2")
        self.text(MARGIN, 738, subtitle, 9, MID)

    def section(self, x: float, y: float, label: str) -> None:
        self.text(x, y, label, 12, BLUE, "F2")


def draw_table(
    page: Page,
    x: float,
    top: float,
    widths: list[float],
    headers: list[str],
    rows: list[list[str]],
    row_height: float = 22,
    font_size: float = 8.5,
) -> float:
    total_width = sum(widths)
    page.rect(x, top - row_height, total_width, row_height, NAVY)
    cursor_x = x
    for header, width in zip(headers, widths):
        page.text(cursor_x + 5, top - row_height + 7, header, font_size, WHITE, "F2")
        cursor_x += width
    y = top - row_height
    for index, row in enumerate(rows):
        y -= row_height
        if index % 2 == 0:
            page.rect(x, y, total_width, row_height, PALE)
        cursor_x = x
        for item, width in zip(row, widths):
            page.text(cursor_x + 5, y + 7, item, font_size, NAVY)
            cursor_x += width
        page.line(x, y, x + total_width, y, LIGHT, 0.4)
    return y


def draw_kpi(page: Page, x: float, y: float, width: float, label: str, value: str) -> None:
    page.rect(x, y, width, 62, PALE)
    page.text(x + 12, y + 38, value, 20, NAVY, "F2")
    page.text(x + 12, y + 17, label, 8.5, MID)


def draw_annual_chart(page: Page, annual_rows: list[dict[str, str]]) -> None:
    chart_x, chart_y = 68, 333
    chart_w, chart_h = 455, 92
    page.line(chart_x, chart_y, chart_x, chart_y + chart_h, MID, 0.7)
    page.line(chart_x, chart_y, chart_x + chart_w, chart_y, MID, 0.7)
    max_value = max(int(row["event_count"]) for row in annual_rows)
    bar_width = 92
    positions = [chart_x + 92, chart_x + 280]
    for index, row in enumerate(annual_rows):
        value = int(row["event_count"])
        bar_height = chart_h * value / max_value
        x = positions[index]
        page.rect(x, chart_y, bar_width, bar_height, BLUE if index == 0 else TEAL)
        page.text(x + 13, chart_y + bar_height + 7, f"{value:,}", 10, NAVY, "F2")
        page.text(x + 28, chart_y - 17, row["event_year_utc"], 9, MID)
    page.text(chart_x - 8, chart_y + chart_h + 8, "Events", 8, MID)


def draw_region_chart(page: Page, region_rows: list[dict[str, str]]) -> None:
    labels = [
        ("Eastern Hemisphere", "eastern_hemisphere_event_count"),
        ("Western Hemisphere", "western_hemisphere_event_count"),
        ("Arctic", "arctic_event_count"),
        ("Antarctic/Southern Ocean", "antarctic_southern_ocean_event_count"),
    ]
    annual = {row["event_year_utc"]: row for row in region_rows}
    x0, top, max_width = 224, 568, 280
    scale = max_width / max(
        int(annual[year][key]) for _, key in labels for year in ("2024", "2025")
    )
    for index, (label, key) in enumerate(labels):
        y = top - index * 64
        page.text(MARGIN, y + 8, label, 8.5, NAVY)
        for offset, year, color in ((0, "2024", BLUE), (22, "2025", TEAL)):
            count = int(annual[year][key])
            width = count * scale
            page.rect(x0, y - offset, width, 12, color)
            page.text(x0 + width + 5, y - offset + 2, f"{count:,}", 7.5, MID)
    page.rect(390, 306, 9, 9, BLUE)
    page.text(404, 307, "2024", 8, MID)
    page.rect(448, 306, 9, 9, TEAL)
    page.text(462, 307, "2025", 8, MID)


def build_pdf(pages: list[Page], destination: Path) -> None:
    objects: list[bytes] = []

    def add_object(content: bytes) -> int:
        objects.append(content)
        return len(objects)

    catalog_id = add_object(b"")
    pages_id = add_object(b"")
    font_regular_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    page_ids: list[int] = []

    for page in pages:
        stream = "\n".join(page.commands).encode("cp1252", "replace")
        stream_id = add_object(
            b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
            + stream + b"\nendstream"
        )
        page_id = add_object(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 {font_regular_id} 0 R "
                f"/F2 {font_bold_id} 0 R >> >> /Contents {stream_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_position = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_position}\n%%EOF\n"
        ).encode("ascii")
    )
    destination.write_bytes(pdf)


def main() -> None:
    annual = read_csv("annual_trends.csv", 2)
    region_pivot = read_csv("annual_region_pivot.csv", 2)
    monthly = read_csv("monthly_trends.csv", 24)
    event_types = read_csv("event_type_summary.csv", 3)
    magnitude = read_csv("magnitude_distribution.csv", 9)
    depth = read_csv("depth_distribution.csv", 6)
    daily = read_csv("region_daily_counts.csv", 1709)
    read_csv("date_drilldown_rollup.csv", 757)
    read_csv("region_month_summary.csv", 96)
    dice = read_csv("event_dice_summary.csv", 60)

    annual = sorted(annual, key=lambda row: row["event_year_utc"])
    region_pivot = sorted(region_pivot, key=lambda row: row["event_year_utc"])
    annual_total = sum(int(row["event_count"]) for row in annual)
    daily_total = sum(int(row["event_count"]) for row in daily)
    dice_total = sum(int(row["event_count"]) for row in dice)
    if annual_total != 14957 or daily_total != 14957 or dice_total != 14957:
        raise ValueError(
            f"Snapshot total mismatch: annual={annual_total}, "
            f"daily={daily_total}, dice={dice_total}"
        )
    if [int(row["event_count"]) for row in annual] != [6397, 8560]:
        raise ValueError("Annual event counts do not match the verified snapshot")
    if [int(row["total_event_count"]) for row in region_pivot] != [6397, 8560]:
        raise ValueError("Region pivot totals do not match annual event counts")

    largest_month = max(monthly, key=lambda row: int(row["event_count"]))
    smallest_month = min(monthly, key=lambda row: int(row["event_count"]))
    largest_daily = max(daily, key=lambda row: int(row["event_count"]))
    annual_change = (8560 - 6397) / 6397 * 100

    page1 = Page(1)
    page1.title(
        "Seismic Event Analytics",
        "Professor presentation summary | Executed PostgreSQL OLAP results",
    )
    page1.text(MARGIN, 704, "2024-2025 global USGS ComCat event snapshot", 11, NAVY, "F2")
    page1.text(
        MARGIN, 685,
        "UTC origin dates; global catalog query; minimum magnitude 4.5.",
        9, MID,
    )
    gap = 12
    kpi_width = (PAGE_WIDTH - 2 * MARGIN - 3 * gap) / 4
    for index, (label, value) in enumerate(
        [
            ("Event fact rows", "14,957"),
            ("Unique event IDs", "14,957"),
            ("Region-date groups", "1,709"),
            ("Daily mismatches", "0"),
        ]
    ):
        draw_kpi(page1, MARGIN + index * (kpi_width + gap), 601, kpi_width, label, value)

    page1.section(MARGIN, 578, "Annual overview")
    draw_table(
        page1, MARGIN, 558,
        [68, 82, 98, 97, 82, 75],
        ["UTC year", "Events", "Avg magnitude", "Max magnitude", "Strong*", "Significant*"],
        [
            [
                row["event_year_utc"],
                f'{int(row["event_count"]):,}',
                row["average_magnitude"],
                f'{float(row["maximum_magnitude"]):.1f}',
                row["strong_event_count"],
                row["significant_event_count"],
            ]
            for row in annual
        ],
        row_height=24,
        font_size=8,
    )
    page1.section(MARGIN, 463, "Annual event counts")
    draw_annual_chart(page1, annual)
    page1.section(MARGIN, 293, "What stands out in this snapshot")
    page1.wrapped(
        MARGIN, 271,
        f"2025 recorded {8560 - 6397:,} more events than 2024 "
        f"({annual_change:.1f}% relative to 2024). Average magnitudes were "
        f"{annual[0]['average_magnitude']} in 2024 and "
        f"{annual[1]['average_magnitude']} in 2025.",
        86, 9, 14,
    )
    page1.wrapped(
        MARGIN, 230,
        f"Highest-count month: {largest_month['event_year_utc']}-"
        f"{int(largest_month['event_month_utc']):02d} "
        f"({int(largest_month['event_count']):,}). Lowest-count month: "
        f"{smallest_month['event_year_utc']}-"
        f"{int(smallest_month['event_month_utc']):02d} "
        f"({int(smallest_month['event_count']):,}).",
        86, 9, 14,
    )
    page1.wrapped(
        MARGIN, 189,
        "*Strong means magnitude >= 6; significant means magnitude >= 7. "
        "These are project-defined thresholds, not USGS classifications.",
        86, 8.5, 13, MID,
    )

    page2 = Page(2)
    page2.title(
        "Regional and Event Composition",
        "Counts are grouped by project-defined region and UTC event-origin date.",
    )
    page2.section(MARGIN, 704, "Events by region and year")
    draw_region_chart(page2, region_pivot)
    draw_table(
        page2, MARGIN, 304,
        [140, 105, 105, 75, 92],
        ["Project region", "2024 events", "2025 events", "Change", "2025 share*"],
        [
            [
                label,
                f'{int(next(row[key] for row in region_pivot if row["event_year_utc"]=="2024")):,}',
                f'{int(next(row[key] for row in region_pivot if row["event_year_utc"]=="2025")):,}',
                f'{int(next(row[key] for row in region_pivot if row["event_year_utc"]=="2025")) - int(next(row[key] for row in region_pivot if row["event_year_utc"]=="2024")):+,}',
                f'{int(next(row[key] for row in region_pivot if row["event_year_utc"]=="2025")) / 8560 * 100:.1f}%',
            ]
            for label, key in [
                ("Eastern Hemisphere", "eastern_hemisphere_event_count"),
                ("Western Hemisphere", "western_hemisphere_event_count"),
                ("Arctic", "arctic_event_count"),
                ("Antarctic/Southern Ocean", "antarctic_southern_ocean_event_count"),
            ]
        ],
        row_height=23,
        font_size=7.6,
    )
    page2.text(MARGIN, 184, "*Share of all 2025 events; row percentages may not sum exactly due to rounding.", 7.5, MID)

    page2.section(MARGIN, 159, "Event types and notable daily group")
    type_text = " | ".join(
        f"{row['event_type']}: {int(row['event_count']):,}"
        for row in event_types
    )
    page2.wrapped(MARGIN, 140, f"Event types: {type_text}.", 88, 8.5, 12)
    page2.wrapped(
        MARGIN, 116,
        f"Largest single region-date group: {largest_daily['region_group']} "
        f"on {largest_daily['utc_date']} ({int(largest_daily['event_count']):,} events).",
        88, 8.5, 12,
    )
    page2.wrapped(
        MARGIN, 76,
        "Region names are coarse Phase 2 groupings, not official tectonic zones.",
        88, 8, 11, MID,
    )

    page3 = Page(3)
    page3.title(
        "Validation, Scope, and Limitations",
        "Reconciliation facts are based on executed SQL and locally checked exports.",
    )
    page3.section(MARGIN, 704, "Warehouse validation")
    validation_rows = [
        ["Event fact rows", "14,957", "PASS"],
        ["Distinct event IDs", "14,957", "PASS"],
        ["Daily Region x UTC Date rows", "1,709", "PASS"],
        ["Daily event_count sum", "14,957", "PASS"],
        ["Daily group measure mismatches", "0", "PASS"],
        ["Unresolved required dimension keys", "0", "PASS"],
        ["Year counts (2024 / 2025)", "6,397 / 8,560", "PASS"],
    ]
    bottom = draw_table(
        page3, MARGIN, 681, [245, 158, 95],
        ["Check", "Observed result", "Status"],
        validation_rows, row_height=25, font_size=8.5,
    )
    page3.section(MARGIN, bottom - 30, "Data scope and interpretation")
    y = bottom - 52
    paragraphs = [
        "Source: USGS FDSN Event Web Service (ComCat), global query. Origin dates are UTC from 2024-01-01 through 2025-12-31; the extraction minimum magnitude is 4.5.",
        "The annual, monthly, regional, magnitude/depth, event-type, and daily findings describe this filtered catalog snapshot. They do not explain causes, estimate all earthquakes, or predict future activity.",
        "Magnitude and depth bands and the strong (>=6), significant (>=7), and shallow (<70 km) flags are project-defined analysis categories. USGS may revise catalog events after extraction.",
        f"Export check: all 10 CSV exports passed local header and row-count checks; annual, daily, and dice summary event totals each reconcile to {annual_total:,}.",
    ]
    for paragraph in paragraphs:
        y = page3.wrapped(MARGIN, y, paragraph, 88, 9, 13, NAVY) - 13
    page3.section(MARGIN, y - 2, "Reproducibility")
    y = page3.wrapped(
        MARGIN, y - 22,
        "Read-only SQL validation: sql/41_validate_olap.sql. OLAP query set: "
        "sql/40_olap_analytics.sql. Existing export files: reports/olap_exports/. "
        "Detailed interpretation: reports/olap_findings.md.",
        88, 8.5, 12, MID,
    )
    page3.wrapped(
        MARGIN, y - 12,
        "This PDF summarizes verified SQL/export results. It is not a Power BI dashboard and contains no fabricated screenshots.",
        88, 8, 11, MID,
    )

    build_pdf([page1, page2, page3], OUTPUT)
    print(f"Created: {OUTPUT}")
    print(f"Bytes: {OUTPUT.stat().st_size}")
    print("Pages: 3")
    print(f"Annual/daily/dice totals checked: {annual_total}/{daily_total}/{dice_total}")
    print(
        "Top month, low month, top region-date: "
        f"{largest_month['event_year_utc']}-{int(largest_month['event_month_utc']):02d} "
        f"({largest_month['event_count']}), "
        f"{smallest_month['event_year_utc']}-{int(smallest_month['event_month_utc']):02d} "
        f"({smallest_month['event_count']}), "
        f"{largest_daily['region_group']} {largest_daily['utc_date']} "
        f"({largest_daily['event_count']})"
    )


if __name__ == "__main__":
    main()
