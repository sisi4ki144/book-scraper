"""Export scraped books to CSV and a formatted Excel report."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from scraper import Book

COLUMNS = [
    # key, header, width, number format
    ("title", "Title", 50, None),
    ("category", "Category", 18, None),
    ("price", "Price (£)", 11, '£#,##0.00'),
    ("rating", "Rating", 9, None),
    ("in_stock", "In stock", 10, None),
    ("stock_count", "Stock qty", 10, None),
    ("reviews", "Reviews", 9, None),
    ("upc", "UPC", 18, None),
    ("url", "URL", 45, None),
    ("image_url", "Image URL", 45, None),
    ("description", "Description", 60, None),
]

HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def to_csv(books: list[Book], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel opens it correctly
        writer = csv.DictWriter(f, fieldnames=[c[0] for c in COLUMNS])
        writer.writeheader()
        for book in books:
            row = book.as_row()
            writer.writerow({key: row[key] for key, *_ in COLUMNS})


def _style_header(ws, widths: list[int]) -> None:
    for col, width in enumerate(widths, start=1):
        cell = ws.cell(row=1, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"


def to_excel(books: list[Book], path: Path, with_details: bool) -> None:
    wb = Workbook()

    # ----- Sheet 1: all books -----
    ws = wb.active
    ws.title = "Books"
    columns = [c for c in COLUMNS if with_details or c[0] not in ("stock_count", "reviews", "upc", "description")]
    ws.append([header for _, header, *_ in columns])

    for book in books:
        row = book.as_row()
        values = []
        for key, *_ in columns:
            value = row[key]
            if key == "rating":
                value = "★" * value + "☆" * (5 - value)
            elif key == "in_stock":
                value = "Yes" if value else "No"
            values.append(value)
        ws.append(values)

    for col, (key, _, _, fmt) in enumerate(columns, start=1):
        if fmt:
            for cell in ws.iter_rows(min_row=2, min_col=col, max_col=col):
                cell[0].number_format = fmt
        if key in ("url", "image_url"):
            for (cell,) in ws.iter_rows(min_row=2, min_col=col, max_col=col):
                cell.hyperlink = cell.value
                cell.font = Font(color="2563EB", underline="single")

    _style_header(ws, [c[2] for c in columns])
    ws.auto_filter.ref = ws.dimensions

    # ----- Sheet 2: summary by category -----
    summary = wb.create_sheet("Summary")
    summary.append(["Category", "Books", "Avg price (£)", "Min price (£)", "Max price (£)", "Avg rating"])
    by_cat: dict[str, list[Book]] = defaultdict(list)
    for book in books:
        by_cat[book.category or "—"].append(book)

    for cat, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
        prices = [b.price for b in items]
        summary.append([
            cat, len(items), round(mean(prices), 2), min(prices), max(prices),
            round(mean(b.rating for b in items), 2),
        ])

    total_row = summary.max_row + 1
    all_prices = [b.price for b in books]
    summary.append([
        "TOTAL", len(books), round(mean(all_prices), 2), min(all_prices), max(all_prices),
        round(mean(b.rating for b in books), 2),
    ])
    for cell in summary[total_row]:
        cell.font = Font(bold=True)
    for row in summary.iter_rows(min_row=2, min_col=3, max_col=5):
        for cell in row:
            cell.number_format = '£#,##0.00'

    _style_header(summary, [26, 9, 15, 15, 15, 12])

    # Bar chart: number of books per category (top 15)
    chart_rows = min(len(by_cat), 15)
    if chart_rows > 1:
        chart = BarChart()
        chart.type = "bar"
        chart.title = "Books per category (top 15)"
        chart.style = 10
        chart.height = 10
        chart.width = 18
        chart.legend = None
        data = Reference(summary, min_col=2, min_row=1, max_row=chart_rows + 1)
        cats = Reference(summary, min_col=1, min_row=2, max_row=chart_rows + 1)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        chart.y_axis.majorGridlines = None
        chart.x_axis.scaling.orientation = "maxMin"  # biggest on top
        summary.add_chart(chart, "H2")

    wb.save(path)
